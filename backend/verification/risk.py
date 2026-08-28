"""Step 28 — Risk Scoring.

Weights are the README's starting values, deliberately kept as named
constants (not hardcoded inline) so they're easy to re-tune from real test
scenarios per the README's own instruction ("Weights should be configurable
and tuned using your test scenarios") without touching the scoring logic.
"""
from backend.verification.agent import VerificationReport

WEIGHTS = {
    "unknown_person": 30,
    "restricted_zone": 30,
    "night_movement": 20,
    "loitering": 10,
    "repeated_entry": 10,
    # Not in the README's original person-oriented table, but Step 45's own
    # demo scenario expects a watchlist plate match to score HIGH risk on
    # its own — the table doesn't cover vehicle candidates at all otherwise.
    "watchlist_match": 70,
}

BANDS = [
    (0, 30, "LOW"),
    (31, 60, "MEDIUM"),
    (61, 80, "HIGH"),
    (81, 100, "CRITICAL"),
]


def score(report: VerificationReport) -> int:
    total = 0
    if report.identity_verification == "unknown":
        total += WEIGHTS["unknown_person"]
    if report.location_verification == "restricted_zone":
        total += WEIGHTS["restricted_zone"]
    if report.time_verification == "night":
        total += WEIGHTS["night_movement"]
    if report.loitering:
        total += WEIGHTS["loitering"]
    if report.repeated_entry:
        total += WEIGHTS["repeated_entry"]
    if report.watchlist_match:
        total += WEIGHTS["watchlist_match"]
    return min(total, 100)


def severity(risk_score: int) -> str:
    for low, high, label in BANDS:
        if low <= risk_score <= high:
            return label
    return "CRITICAL"


def score_and_severity(report: VerificationReport):
    s = score(report)
    return s, severity(s)
