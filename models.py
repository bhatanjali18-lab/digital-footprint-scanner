from datetime import datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    gmails = db.relationship("GmailAccount", backref="user", cascade="all, delete-orphan")
    scores = db.relationship("Score", backref="user", cascade="all, delete-orphan")


class GmailAccount(db.Model):
    __tablename__ = "gmail_accounts"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    gmail_address = db.Column(db.String(150), nullable=False)
    refresh_token = db.Column(db.Text, nullable=True)  # ENCRYPTED; empty for demo accounts
    needs_reconnect = db.Column(db.Boolean, nullable=False, default=False)
    last_scan = db.Column(db.DateTime, nullable=True)
    websites = db.relationship("Website", backref="gmail", cascade="all, delete-orphan")


class Website(db.Model):
    """Only the website name, category, which Gmail, date and risk are saved.
    Email subject/body are NEVER stored."""
    __tablename__ = "websites"
    id = db.Column(db.Integer, primary_key=True)
    gmail_id = db.Column(db.Integer, db.ForeignKey("gmail_accounts.id"), nullable=False)
    website = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(50), nullable=False, default="Others")
    first_seen_date = db.Column(db.DateTime, nullable=False)
    risk = db.Column(db.String(10), nullable=False, default="Low")
    __table_args__ = (db.UniqueConstraint("gmail_id", "website", name="uq_gmail_website"),)


class Score(db.Model):
    __tablename__ = "scores"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
