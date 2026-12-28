from collections import Counter
from datetime import datetime

from flask import Blueprint, flash, jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required, logout_user

from models import Score, Website, db
from services.scorer import account_risk, age_days, compute_score

dashboard_bp = Blueprint("dashboard", __name__)


def user_rows(user):
    rows = []
    for acc in user.gmails:
        for w in acc.websites:
            rows.append({
                "website": w.website,
                "category": w.category,
                "first_seen_date": w.first_seen_date,
                "risk": account_risk(w.category, w.first_seen_date),
                "gmail": acc.gmail_address,
            })
    return rows


def store_score(user):
    rows = user_rows(user)
    score, _, _ = compute_score(rows)
    db.session.add(Score(user_id=user.id, score=score))
    db.session.commit()
    return score


@dashboard_bp.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return redirect(url_for("auth.login"))


@dashboard_bp.route("/dashboard")
@login_required
def dashboard():
    rows = user_rows(current_user)
    now = datetime.utcnow()
    for r in rows:
        days = age_days(r["first_seen_date"], now)
        r["age_text"] = f"{days // 365}y {(days % 365) // 30}m" if days >= 365 else f"{days // 30}m {days % 30}d"
        r["date_text"] = r["first_seen_date"].strftime("%d %b %Y")
    rows.sort(key=lambda r: ({"High": 0, "Medium": 1, "Low": 2}[r["risk"]], r["website"]))

    score, level, dup_sites = compute_score(rows, now)
    cats = Counter(r["category"] for r in rows)
    risks = Counter(r["risk"] for r in rows)
    history = (Score.query.filter_by(user_id=current_user.id)
               .order_by(Score.date.desc()).limit(10).all())[::-1]
    return render_template(
        "dashboard.html", rows=rows, score=score, level=level, dup_sites=dup_sites,
        total=len(rows), unique_sites=len({r["website"] for r in rows}),
        gmail_count=len(current_user.gmails),
        cat_labels=list(cats.keys()), cat_values=list(cats.values()),
        high=risks.get("High", 0), medium=risks.get("Medium", 0), low=risks.get("Low", 0),
        hist_labels=[h.date.strftime("%d %b") for h in history],
        hist_values=[h.score for h in history],
    )


@dashboard_bp.route("/settings")
@login_required
def settings():
    return render_template("settings.html")


@dashboard_bp.route("/delete-my-data", methods=["POST"])
@login_required
def delete_data():
    for acc in current_user.gmails:
        Website.query.filter_by(gmail_id=acc.id).delete()
    Score.query.filter_by(user_id=current_user.id).delete()
    db.session.commit()
    flash("All saved website data deleted.", "success")
    return redirect(url_for("dashboard.dashboard"))
