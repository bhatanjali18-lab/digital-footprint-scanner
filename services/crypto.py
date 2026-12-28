"""Encrypt the Google refresh token before saving it in the database."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app


def _fernet():
    key = current_app.config.get("ENCRYPTION_KEY")
    if key:
        return Fernet(key.encode())
    # No key given: derive one from SECRET_KEY so the app still works out of the box.
    digest = hashlib.sha256(current_app.config["SECRET_KEY"].encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(text):
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token):
    """Return the plain text, or None if the value is empty or cannot be decrypted."""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None
