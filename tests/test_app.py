import os
import sys
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from config import Config
from models import GmailAccount, Website, db
from services.crypto import decrypt
from services.categorizer import categorize
from services.extractor import normalize_domain, website_from_sender
from services.scanner import scan_gmail
from services.scorer import account_risk, compute_score


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test"
    WTF_CSRF_ENABLED = False


class FakeGmail:
    """Mimics googleapiclient Gmail service with 2 pages of messages."""
    def __init__(self, msgs):
        self.msgs = msgs

    def users(self):
        return self

    def messages(self):
        return self

    def list(self, userId, q, maxResults, pageToken=None):
        assert "subject:" in q
        ids = list(self.msgs)
        page = ids[:2] if pageToken is None else ids[2:]
        out = {"messages": [{"id": i} for i in page]}
        if pageToken is None:
            out["nextPageToken"] = "p2"
        return _Exec(out)

    def get(self, userId, id, format, metadataHeaders):
        assert format == "metadata" and metadataHeaders == ["From", "Date"]
        frm, date = self.msgs[id]
        return _Exec({"payload": {"headers": [
            {"name": "From", "value": frm}, {"name": "Date", "value": date}]}})


class _Exec:
    def __init__(self, v):
        self.v = v

    def execute(self):
        return self.v


class UnitTests(unittest.TestCase):
    def test_domain(self):
        self.assertEqual(normalize_domain("mail.netflix.com"), "netflix.com")
        self.assertEqual(normalize_domain("shop.example.co.in"), "example.co.in")
        self.assertEqual(website_from_sender("Netflix <info@members.netflix.com>"), "netflix.com")
        self.assertIsNone(website_from_sender("Google <no-reply@accounts.google.com>"))
        self.assertIsNone(website_from_sender("x <a@mail.amazonses.com>"))
        self.assertIsNone(website_from_sender("garbage"))

    def test_category(self):
        self.assertEqual(categorize("hdfcbank.com"), "Finance")
        self.assertEqual(categorize("instagram.com"), "Social")
        self.assertEqual(categorize("randomsite.xyz"), "Others")

    def test_risk_and_score(self):
        now = datetime(2026, 12, 1)
        old = now - timedelta(days=1000)
        self.assertEqual(account_risk("Finance", old, now), "High")      # 1+2+2 = 5
        self.assertEqual(account_risk("Social", now, now), "Low")        # 2
        self.assertEqual(account_risk("Finance", now, now), "Medium")    # 3
        rows = [
            {"website": "a.com", "category": "Finance", "first_seen_date": old},   # -1 -4 -2 = -7
            {"website": "b.com", "category": "Others", "first_seen_date": now},    # -1
            {"website": "b.com", "category": "Others", "first_seen_date": now},    # -1, dup -3
        ]
        score, level, dups = compute_score(rows, now)
        self.assertEqual(score, 100 - 7 - 1 - 1 - 3)
        self.assertEqual(dups, ["b.com"])
        self.assertEqual(level, "Low")
        self.assertEqual(compute_score([], now)[0], 100)

    def test_scanner_dedupe_and_oldest_date(self):
        msgs = {
            "1": ("Netflix <a@mail.netflix.com>", "Mon, 05 Jan 2026 10:00:00 +0000"),
            "2": ("Netflix <b@info.netflix.com>", "Tue, 03 Jan 2023 10:00:00 +0000"),
            "3": ("HDFC <x@hdfcbank.com>", "Wed, 01 Feb 2025 10:00:00 +0530"),
            "4": ("Google <n@accounts.google.com>", "Wed, 01 Feb 2025 10:00:00 +0000"),
            "5": ("Bad <nodate@foo.com>", "not a date"),
        }
        res = scan_gmail(FakeGmail(msgs))
        sites = {r["website"]: r for r in res}
        self.assertEqual(set(sites), {"netflix.com", "hdfcbank.com"})
        self.assertEqual(sites["netflix.com"]["first_seen_date"].year, 2023)
        self.assertEqual(sites["hdfcbank.com"]["category"], "Finance")


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.c = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.drop_all()

    def register(self, email="a@b.com"):
        return self.c.post("/register", data={"name": "A", "email": email, "password": "secret1"},
                           follow_redirects=True)

    def test_requires_login(self):
        r = self.c.get("/dashboard")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_register_login_logout(self):
        r = self.register()
        self.assertIn(b"Connect Gmail", r.data)
        self.c.get("/logout")
        bad = self.c.post("/login", data={"email": "a@b.com", "password": "wrong"})
        self.assertIn(b"Wrong email or password", bad.data)
        ok = self.c.post("/login", data={"email": "a@b.com", "password": "secret1"},
                         follow_redirects=True)
        self.assertIn(b"Welcome", ok.data)
        dup = self.register()
        self.assertIn(b"already registered", dup.data)

    def test_demo_dashboard_and_delete(self):
        self.register()
        r = self.c.post("/demo-data", follow_redirects=True)
        self.assertIn(b"Digital Footprint Score", r.data)
        self.assertIn(b"netflix.com", r.data)
        self.assertIn(b"Same website in 2+ Gmails", r.data)   # netflix in both demo Gmails
        r = self.c.post("/delete-my-data", follow_redirects=True)
        self.assertIn(b"No websites found", r.data)

    def test_remove_gmail_other_user_blocked(self):
        self.register()
        self.c.post("/demo-data")
        self.c.get("/logout")
        self.register("z@z.com")
        r = self.c.post("/remove-gmail/1")
        self.assertEqual(r.status_code, 404)

    def test_pages_load(self):
        self.register()
        for path in ["/connect-gmail", "/scan", "/settings", "/dashboard"]:
            self.assertEqual(self.c.get(path).status_code, 200, path)


class FakeFlow:
    code_verifier = None
    credentials = SimpleNamespace(refresh_token="rt-123")

    def authorization_url(self, **kw):
        assert kw["access_type"] == "offline" and kw["prompt"] == "consent"
        return ("https://accounts.google.com/o/oauth2/auth?x=1", "S")

    def fetch_token(self, authorization_response):
        pass


class FakeProfileService:
    def users(self):
        return self

    def getProfile(self, userId):
        return _Exec({"emailAddress": "me@gmail.com"})


SCAN_MSGS = {
    "1": ("Netflix <a@mail.netflix.com>", "Mon, 05 Jan 2026 10:00:00 +0000"),
    "2": ("HDFC <x@hdfcbank.com>", "Wed, 01 Feb 2021 10:00:00 +0000"),
}


class OAuthTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.c = self.app.test_client()
        self.c.post("/register", data={"name": "A", "email": "a@b.com", "password": "secret1"})

    def tearDown(self):
        with self.app.app_context():
            db.drop_all()

    def _connect(self):
        with self.c.session_transaction() as s:
            s["oauth_state"] = "S"
        with mock.patch("routes.gmail._flow", lambda state=None: FakeFlow()), \
                mock.patch("googleapiclient.discovery.build", lambda *a, **k: FakeProfileService()):
            return self.c.get("/oauth2callback?state=S&code=abc", follow_redirects=True)

    def test_start_redirects_to_google(self):
        with mock.patch("routes.gmail._flow", lambda state=None: FakeFlow()):
            r = self.c.get("/connect-gmail/start")
        self.assertEqual(r.status_code, 302)
        self.assertIn("accounts.google.com", r.headers["Location"])
        with self.c.session_transaction() as s:
            self.assertEqual(s["oauth_state"], "S")

    def test_start_without_credentials_file(self):
        r = self.c.get("/connect-gmail/start", follow_redirects=True)   # no client_secret.json
        self.assertIn(b"Google credentials not found", r.data)

    def test_callback_success_encrypts_token(self):
        r = self._connect()
        self.assertIn(b"Connected me@gmail.com", r.data)
        with self.app.app_context():
            acc = GmailAccount.query.one()
            self.assertEqual(acc.gmail_address, "me@gmail.com")
            self.assertNotIn("rt-123", acc.refresh_token)          # stored encrypted
            self.assertEqual(decrypt(acc.refresh_token), "rt-123")

    def test_callback_bad_state_and_denied(self):
        with self.c.session_transaction() as s:
            s["oauth_state"] = "S"
        r = self.c.get("/oauth2callback?state=WRONG&code=abc", follow_redirects=True)
        self.assertIn(b"invalid or expired", r.data)
        r = self.c.get("/oauth2callback?error=access_denied", follow_redirects=True)
        self.assertIn(b"nothing was connected", r.data)
        with self.app.app_context():
            self.assertEqual(GmailAccount.query.count(), 0)

    def test_scan_saves_only_website_data(self):
        self._connect()
        seen = {}

        def fake_service(token):
            seen["token"] = token
            return FakeGmail(SCAN_MSGS)
        with mock.patch("routes.gmail._service_for", fake_service):
            r = self.c.post("/scan", follow_redirects=True)
        self.assertEqual(seen["token"], "rt-123")                  # decrypted before use
        self.assertIn(b"2 websites found", r.data)
        with self.app.app_context():
            sites = {w.website: w for w in Website.query.all()}
            self.assertEqual(set(sites), {"netflix.com", "hdfcbank.com"})
            self.assertEqual(sites["hdfcbank.com"].risk, "High")   # finance + older than 2y
            cols = {c.name for c in Website.__table__.columns}
            self.assertEqual(cols, {"id", "gmail_id", "website", "category", "first_seen_date", "risk"})

    def test_revoked_access_marks_reconnect(self):
        from google.auth.exceptions import RefreshError
        self._connect()
        with mock.patch("routes.gmail._service_for", lambda t: object()), \
                mock.patch("routes.gmail.scan_gmail", side_effect=RefreshError("revoked")):
            r = self.c.post("/scan", follow_redirects=True)
        self.assertIn(b"Please reconnect", r.data)
        with self.app.app_context():
            self.assertTrue(GmailAccount.query.one().needs_reconnect)
        page = self.c.get("/connect-gmail")
        self.assertIn(b"Reconnect", page.data)

    def test_remove_revokes_at_google(self):
        self._connect()
        with mock.patch("routes.gmail._revoke_token", return_value=True) as rv:
            r = self.c.post("/remove-gmail/1", follow_redirects=True)
        rv.assert_called_once_with("rt-123")
        self.assertIn(b"Google access was revoked", r.data)
        with self.app.app_context():
            self.assertEqual(GmailAccount.query.count(), 0)


class CsrfTests(unittest.TestCase):
    def test_post_without_token_is_rejected(self):
        class Cfg(TestConfig):
            WTF_CSRF_ENABLED = True
        app = create_app(Cfg)
        r = app.test_client().post("/login", data={"email": "a@b.com", "password": "x"})
        self.assertEqual(r.status_code, 400)
        with app.app_context():
            db.drop_all()


if __name__ == "__main__":
    unittest.main()
