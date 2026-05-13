import re
import smtplib
import logging
import socket
import dns.resolver
from config import EMAIL_PATTERNS

logger = logging.getLogger(__name__)


def _clean(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower().strip())


def generate_email_candidates(first: str, last: str, domain: str) -> list[str]:
    if not domain or (not first and not last):
        return []

    f = _clean(first)
    l = _clean(last)
    d = domain.lower().strip()

    candidates = []
    for pattern in EMAIL_PATTERNS:
        try:
            email = pattern.format(f=f, l=l, d=d)
            if "@" in email and "." in email.split("@")[1]:
                candidates.append(email.lower())
        except (KeyError, IndexError):
            continue

    seen = set()
    unique = []
    for e in candidates:
        if e not in seen and len(e) > 5:
            seen.add(e)
            unique.append(e)
    return unique


def _get_mx_server(domain: str) -> str:
    try:
        records = dns.resolver.resolve(domain, "MX")
        mx = sorted(records, key=lambda r: r.preference)[0]
        return str(mx.exchange).rstrip(".")
    except Exception:
        return ""


def _smtp_verify(email: str, mx_host: str) -> bool:
    try:
        with smtplib.SMTP(mx_host, 25, timeout=8) as smtp:
            smtp.ehlo("gmail.com")
            smtp.mail("verify@gmail.com")
            code, _ = smtp.rcpt(email)
            return code == 250
    except Exception:
        return False


def verify_email_smtp(email: str) -> str:
    """
    Returns: 'Verified', 'Invalid', or 'Unknown'
    SMTP-based verification — no API needed.
    """
    domain = email.split("@")[-1] if "@" in email else ""
    if not domain:
        return "Unknown"

    mx_host = _get_mx_server(domain)
    if not mx_host:
        return "Unknown"

    try:
        result = _smtp_verify(email, mx_host)
        return "Verified" if result else "Invalid"
    except Exception:
        return "Unknown"


def find_best_email(first: str, last: str, domain: str, verify: bool = True) -> tuple[str, str]:
    """
    Returns (email, status).
    Tries all patterns, optionally SMTP-verifies each.
    """
    candidates = generate_email_candidates(first, last, domain)
    if not candidates:
        return "", ""

    if not verify:
        return candidates[0], "Guessed"

    domain_lower = domain.lower().strip()

    # Skip SMTP verify for providers that block it
    no_smtp_domains = {
        "gmail.com", "yahoo.com", "outlook.com", "hotmail.com",
        "microsoft.com", "google.com", "apple.com",
    }
    if domain_lower in no_smtp_domains:
        return candidates[0], "Guessed"

    mx_host = _get_mx_server(domain_lower)
    if not mx_host:
        return candidates[0], "Guessed"

    for email in candidates:
        status = "Unknown"
        try:
            ok = _smtp_verify(email, mx_host)
            if ok:
                return email, "Verified"
            status = "Invalid"
        except Exception:
            status = "Unknown"

        if status == "Unknown":
            return email, "Guessed"

    return candidates[0], "Guessed"


def extract_email_from_text(text: str) -> str:
    """Pull any email address found in raw text."""
    match = re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,6}", text, re.IGNORECASE)
    return match.group(0).lower() if match else ""
