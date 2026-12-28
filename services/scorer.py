"""Risk and Digital Footprint Score.

Per-account risk points = 1 + category points + 2 if older than 2 years
    category points: Finance +2, Social +1, Shopping +1, others 0
    risk: >=5 High, 3-4 Medium, <=2 Low

Score: start at 100, then subtract
    1 per account, +4 per finance account, +2 per social account, +2 per shopping account,
    +2 per account older than 2 years, +3 per website found in 2 or more Gmails.
    Minimum 0.   80-100 Low | 50-79 Medium | 0-49 High
"""
from collections import Counter
from datetime import datetime

CATEGORY_POINTS = {"Finance": 2, "Social": 1, "Shopping": 1}
OLD_DAYS = 365 * 2


def age_days(first_seen, now=None):
    now = now or datetime.utcnow()
    return max((now - first_seen).days, 0)


def account_risk(category, first_seen, now=None):
    points = 1 + CATEGORY_POINTS.get(category, 0)
    if age_days(first_seen, now) > OLD_DAYS:
        points += 2
    if points >= 5:
        return "High"
    if points >= 3:
        return "Medium"
    return "Low"


def level_of(score):
    if score >= 80:
        return "Low"
    if score >= 50:
        return "Medium"
    return "High"


def compute_score(rows, now=None):
    """rows: list of dicts with keys website, category, first_seen_date.
    Returns (score, level, duplicate_sites)."""
    now = now or datetime.utcnow()
    score = 100
    site_counts = Counter(r["website"] for r in rows)
    for r in rows:
        score -= 1
        if r["category"] == "Finance":
            score -= 4
        elif r["category"] == "Social":
            score -= 2
        elif r["category"] == "Shopping":
            score -= 2
        if age_days(r["first_seen_date"], now) > OLD_DAYS:
            score -= 2
    dup_sites = [s for s, n in site_counts.items() if n >= 2]
    score -= 3 * len(dup_sites)
    score = max(score, 0)
    return score, level_of(score), dup_sites
