"""Get a clean website name from a 'From' header.
mail.netflix.com -> netflix.com ; Netflix <info@members.netflix.com> -> netflix.com"""
import re
from email.utils import parseaddr

# Common two-part endings, so shop.example.co.in -> example.co.in
TWO_PART_TLDS = {
    "co.in", "co.uk", "com.au", "co.jp", "com.br", "co.nz", "co.za", "ac.in",
    "org.in", "net.in", "gov.in", "edu.in", "com.sg", "com.cn", "org.uk",
}

# Not real "websites the user registered on"
IGNORED = {"google.com", "gmail.com", "googlemail.com", "accounts.google.com"}

# Mail-sending services: skip them, the real website is not in the domain
MAIL_SERVICES = {
    "amazonses.com", "sendgrid.net", "mailchimp.com", "mandrillapp.com",
    "mailgun.org", "sparkpostmail.com", "mcsv.net", "rsgsv.net",
}


def normalize_domain(domain):
    domain = domain.lower().strip().strip(".")
    parts = domain.split(".")
    if len(parts) <= 2:
        return domain
    last_two = ".".join(parts[-2:])
    if last_two in TWO_PART_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])
    return last_two


def website_from_sender(from_header):
    """Return a clean website name, or None if it should be ignored."""
    if not from_header:
        return None
    _, addr = parseaddr(from_header)
    if "@" not in addr:
        return None
    domain = addr.split("@")[-1]
    if not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", domain.lower()):
        return None
    site = normalize_domain(domain)
    if site in IGNORED or site in MAIL_SERVICES:
        return None
    return site
