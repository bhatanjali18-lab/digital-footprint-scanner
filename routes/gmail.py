import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)
from flask_login import current_user, login_required

from models import GmailAccount, Website, db
from services.categorizer import categorize
from services.crypto import decrypt, encrypt
from services.scanner import scan_gmail
from services.scorer import account_risk

gmail_bp = Blueprint("gmail", __name__)


# ---------------------------------------------------------------- OAuth helpers
def _flow(state=None):
    from google_auth_oauthlib.flow import Flow
    cfg = current_app.config
    flow = Flow.from_client_secrets_file(
        cfg["GOOGLE_CLIENT_SECRETS_FILE"], scopes=cfg["GOOGLE_SCOPES"], state=state
    )
    flow.redirect_uri = cfg["GOOGLE_REDIRECT_URI"]
    return flow


def _service_for(refresh_token):
    """Build a Gmail client from a (decrypted) refresh token. Google refreshes the
    short-lived access token automatically."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    cfg = current_app.config
    with open(cfg["GOOGLE_CLIENT_SECRETS_FILE"]) as f:
        info = json.load(f)
    info = info.get("web") or info.get("installed")
    creds = Credentials(
        token=None, refresh_token=refresh_token,
        token_uri=info["token_uri"], client_id=info["client_id"],
        client_secret=info["client_secret"], scopes=cfg["GOOGLE_SCOPES"],
    )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _revoke_token(token):
    """Tell Google to cancel this token (best effort, never crashes the app)."""
    try:
        data = urllib.parse.urlencode({"token": token}).encode()
        req = urllib.request.Request("https://oauth2.googleapis.com/revoke", data=data,
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        urllib.request.urlopen(req, timeout=8)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- pages
@gmail_bp.route("/connect-gmail")
@login_required
def connect():
    return render_template("connect.html", gmails=current_user.gmails)


@gmail_bp.route("/connect-gmail/start")
@login_required
def start():
    try:
        flow = _flow()
    except Exception:
        flash("Google credentials not found. Add client_secret.json (see README, "
              "run python check_setup.py) or use the demo data button.", "error")
        return redirect(url_for("gmail.connect"))
    url, state = flow.authorization_url(
        access_type="offline",          # gives us a refresh token
        prompt="consent",               # always return the refresh token
        include_granted_scopes="true",
    )
    session["oauth_state"] = state
    session["code_verifier"] = getattr(flow, "code_verifier", None)
    return redirect(url)


@gmail_bp.route("/oauth2callback")
@login_required
def callback():
    from googleapiclient.discovery import build

    if request.args.get("error"):
        flash("Google access was not given, so nothing was connected.", "error")
        return redirect(url_for("gmail.connect"))

    state = session.pop("oauth_state", None)
    verifier = session.pop("code_verifier", None)
    if not state or state != request.args.get("state"):
        flash("The login session is invalid or expired. Please try again.", "error")
        return redirect(url_for("gmail.connect"))

    try:
        flow = _flow(state=state)
        flow.code_verifier = verifier
        flow.fetch_token(authorization_response=request.url)
        creds = flow.credentials
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        address = service.users().getProfile(userId="me").execute()["emailAddress"]
    except Exception as e:
        flash(f"Could not connect Gmail: {e}", "error")
        return redirect(url_for("gmail.connect"))

    acc = GmailAccount.query.filter_by(user_id=current_user.id, gmail_address=address).first()
    token = creds.refresh_token or (decrypt(acc.refresh_token) if acc else None)
    if not token:
        flash("Google did not give a refresh token. Remove this app in your Google Account "
              "(Security, Third-party access) and connect again.", "error")
        return redirect(url_for("gmail.connect"))

    if not acc:
        acc = GmailAccount(user_id=current_user.id, gmail_address=address)
        db.session.add(acc)
    acc.refresh_token = encrypt(token)
    acc.needs_reconnect = False
    db.session.commit()
    flash(f"Connected {address}. Now press Scan.", "success")
    return redirect(url_for("gmail.connect"))


# ---------------------------------------------------------------- scan
def save_results(acc, results):
    """Save only: website, category, first_seen_date, risk (per Gmail). Dedupe by (gmail, website)."""
    existing = {w.website: w for w in acc.websites}
    for r in results:
        w = existing.get(r["website"])
        if w:
            if r["first_seen_date"] < w.first_seen_date:
                w.first_seen_date = r["first_seen_date"]
            w.category = r["category"]
            w.risk = account_risk(w.category, w.first_seen_date)
        else:
            db.session.add(Website(gmail_id=acc.id, **r))
    acc.last_scan = datetime.utcnow()
    db.session.commit()


@gmail_bp.route("/scan", methods=["GET", "POST"])
@login_required
def scan():
    if request.method == "POST":
        from google.auth.exceptions import RefreshError
        count = 0
        for acc in current_user.gmails:
            if acc.needs_reconnect:
                flash(f"{acc.gmail_address} needs to be reconnected first.", "error")
                continue
            if not acc.refresh_token:
                continue  # demo account
            token = decrypt(acc.refresh_token)
            if not token:
                acc.needs_reconnect = True
                db.session.commit()
                flash(f"{acc.gmail_address}: saved token is unreadable. Please reconnect.", "error")
                continue
            try:
                results = scan_gmail(_service_for(token))
            except RefreshError:
                # user revoked access, or token expired
                acc.needs_reconnect = True
                db.session.commit()
                flash(f"Access for {acc.gmail_address} was removed or expired. Please reconnect.", "error")
                continue
            except Exception as e:  # keep going with other Gmails
                flash(f"Could not scan {acc.gmail_address}: {e}", "error")
                continue
            save_results(acc, results)
            count += len(results)
        from routes.dashboard import store_score
        store_score(current_user)
        flash(f"Scan finished. {count} websites found.", "success")
        return redirect(url_for("dashboard.dashboard"))
    return render_template("scan.html", gmails=current_user.gmails)


# ---------------------------------------------------------------- demo + remove
@gmail_bp.route("/demo-data", methods=["POST"])
@login_required
def demo_data():
    """Adds a demo Gmail with sample websites so the dashboard works without Google."""
    now = datetime.utcnow()
    sample = [
        ("netflix.com", 900), ("instagram.com", 1500), ("hdfcbank.com", 1200),
        ("amazon.in", 1100), ("github.com", 700), ("leetcode.com", 400),
        ("naukri.com", 300), ("zomato.com", 200), ("coursera.org", 850),
        ("paytm.com", 100), ("linkedin.com", 600), ("spotify.com", 50),
    ]
    acc = GmailAccount.query.filter_by(user_id=current_user.id, gmail_address="demo1@example.com").first()
    if not acc:
        acc = GmailAccount(user_id=current_user.id, gmail_address="demo1@example.com")
        db.session.add(acc)
        db.session.flush()
        acc2 = GmailAccount(user_id=current_user.id, gmail_address="demo2@example.com")
        db.session.add(acc2)
        db.session.flush()
        for site, days in sample:
            cat = categorize(site)
            d = now - timedelta(days=days)
            db.session.add(Website(gmail_id=acc.id, website=site, category=cat,
                                   first_seen_date=d, risk=account_risk(cat, d)))
        for site, days in [("netflix.com", 300), ("flipkart.com", 800), ("facebook.com", 1700)]:
            cat = categorize(site)
            d = now - timedelta(days=days)
            db.session.add(Website(gmail_id=acc2.id, website=site, category=cat,
                                   first_seen_date=d, risk=account_risk(cat, d)))
        db.session.commit()
    from routes.dashboard import store_score
    store_score(current_user)
    flash("Demo data added.", "success")
    return redirect(url_for("dashboard.dashboard"))


@gmail_bp.route("/remove-gmail/<int:gmail_id>", methods=["POST"])
@login_required
def remove(gmail_id):
    acc = GmailAccount.query.filter_by(id=gmail_id, user_id=current_user.id).first_or_404()
    token = decrypt(acc.refresh_token)
    revoked = _revoke_token(token) if token else False   # also cancel access at Google
    db.session.delete(acc)
    db.session.commit()
    from routes.dashboard import store_score
    store_score(current_user)
    flash("Gmail removed and its data deleted." + (" Google access was revoked." if revoked else ""),
          "success")
    return redirect(url_for("gmail.connect"))
