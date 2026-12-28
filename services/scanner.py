"""Scan one Gmail for registration / verification emails.

Privacy: we ask Gmail only for the 'From' and 'Date' headers (format=metadata).
Subject and body are never requested and never saved."""
from datetime import datetime
from email.utils import parsedate_to_datetime

from .categorizer import categorize
from .extractor import website_from_sender
from .scorer import account_risk

SEARCH_QUERY = (
    'subject:(verify OR verification OR "confirm your email" OR "confirm your account" '
    'OR welcome OR "activate your account" OR "registration" OR "thanks for signing up" '
    'OR "complete your registration" OR "verify your email")'
)


def _header(headers, name):
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value")
    return None


def _parse_date(value):
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is not None:
            dt = dt.astimezone(tz=None).replace(tzinfo=None)
        return dt
    except Exception:
        return None


def scan_gmail(service, max_messages=2000):
    """service: an authorised Gmail API client (googleapiclient). Returns list of dicts:
    {website, category, first_seen_date, risk} - one per website (oldest date kept)."""
    found = {}
    page_token = None
    seen = 0
    while True:
        resp = service.users().messages().list(
            userId="me", q=SEARCH_QUERY, maxResults=100, pageToken=page_token
        ).execute()
        for m in resp.get("messages", []):
            seen += 1
            msg = service.users().messages().get(
                userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Date"]
            ).execute()
            headers = msg.get("payload", {}).get("headers", [])
            site = website_from_sender(_header(headers, "From"))
            date = _parse_date(_header(headers, "Date") or "")
            if not site or not date:
                continue
            if site not in found or date < found[site]:
                found[site] = date
            if seen >= max_messages:
                break
        page_token = resp.get("nextPageToken")
        if not page_token or seen >= max_messages:
            break

    results = []
    for site, date in sorted(found.items()):
        cat = categorize(site)
        results.append({
            "website": site,
            "category": cat,
            "first_seen_date": date,
            "risk": account_risk(cat, date),
        })
    return results
