"""
Scrape company-level info: Industry, Size, HQ, Phone, Website
Sources: LinkedIn company page → DDG snippet → company website
"""

import re
import time
import logging
import requests
from bs4 import BeautifulSoup

try:
    from ddgs import DDGS
    _ddgs_available = True
except ImportError:
    _ddgs_available = False

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def _get(url: str, timeout: int = 12) -> requests.Response | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code == 200:
            return r
    except Exception as e:
        logger.debug(f"GET {url}: {e}")
    return None


def _ddg(query: str, n: int = 5) -> list[dict]:
    if not _ddgs_available:
        return []
    try:
        with DDGS() as d:
            return [{"title": r.get("title",""), "url": r.get("href",""), "snippet": r.get("body","")}
                    for r in d.text(query, max_results=n)]
    except Exception:
        return []


# ── LinkedIn company about page ────────────────────────────────────────────────

def _scrape_linkedin_about(linkedin_url: str) -> dict:
    """
    Try to access LinkedIn company /about page.
    LinkedIn often redirects to login, but public pages sometimes work.
    """
    info = {}
    about_url = linkedin_url.rstrip("/") + "/about/" if "/about" not in linkedin_url else linkedin_url
    resp = _get(about_url)
    if not resp:
        return info

    soup = BeautifulSoup(resp.text, "lxml")
    text = soup.get_text(separator="\n", strip=True)
    lines = [l.strip() for l in text.split("\n") if l.strip()]

    # Extract structured fields from the About section
    field_map = {
        "website":          ("Website",   r"https?://\S+"),
        "industry":         ("Industry",  None),
        "company size":     ("Company Size", r"\d[\d,\s\-+]* employees?"),
        "headquarters":     ("Headquarters", None),
        "phone":            ("Phone",     r"[\+\d][\d\s\-\(\)]{7,20}"),
        "employees":        ("Company Size", r"\d[\d,\s\-+]* employees?"),
    }

    for i, line in enumerate(lines):
        line_lower = line.lower()
        for key, (field, pattern) in field_map.items():
            if key in line_lower and field not in info:
                # Value is usually on the next line
                value = lines[i + 1] if i + 1 < len(lines) else ""
                if pattern:
                    m = re.search(pattern, value, re.IGNORECASE) or re.search(pattern, line, re.IGNORECASE)
                    value = m.group(0).strip() if m else value
                if value and len(value) < 150:
                    info[field] = value

    return info


# ── DDG snippet extraction ────────────────────────────────────────────────────

def _extract_from_snippet(company_name: str) -> dict:
    info = {}

    # Search for company overview
    results = _ddg(f'"{company_name}" venture capital headquarters employees industry', n=5)
    time.sleep(1.5)

    all_text = " ".join(f"{r['title']} {r['snippet']}" for r in results)

    # Employee count
    emp = re.search(r"(\d[\d,]+)\s*(?:to\s*\d[\d,]+)?\s*employees?", all_text, re.IGNORECASE)
    if not emp:
        emp = re.search(r"(\d+[-–]\d+)\s*employees?", all_text, re.IGNORECASE)
    if emp:
        info["Company Size"] = emp.group(0).strip()

    # Headquarters / location
    hq = re.search(
        r"(?:headquartered?|based|offices?)\s+in\s+([A-Z][a-zA-Z\s,]{3,40})",
        all_text, re.IGNORECASE
    )
    if hq:
        info["Headquarters"] = hq.group(1).strip().rstrip(",")

    # Industry
    ind = re.search(
        r"(venture\s+capital|private\s+equity|investment\s+management|asset\s+management"
        r"|hedge\s+fund|growth\s+equity|impact\s+investing)",
        all_text, re.IGNORECASE
    )
    if ind:
        info["Industry"] = ind.group(1).strip().title()

    # Phone
    phone = re.search(r"(?:phone|tel|call)[:\s]+([+\d][\d\s\-\(\)]{7,20})", all_text, re.IGNORECASE)
    if phone:
        info["Phone"] = phone.group(1).strip()

    return info


# ── Company website footer/about ──────────────────────────────────────────────

def _extract_from_website(website: str, company_name: str) -> dict:
    info = {}
    if not website:
        return info

    for path in ["", "/about", "/contact", "/about-us"]:
        resp = _get(website.rstrip("/") + path, timeout=10)
        if not resp:
            continue

        soup = BeautifulSoup(resp.text, "lxml")
        for tag in soup(["script", "style", "nav"]):
            tag.decompose()
        text = soup.get_text(separator=" ", strip=True)

        # Phone
        if "Phone" not in info:
            phone = re.search(r"(?<!\d)[+]?[\d][\d\s\-\(\)\.]{8,18}(?!\d)", text)
            if phone:
                ph = phone.group(0).strip()
                if len(re.sub(r"\D", "", ph)) >= 7:
                    info["Phone"] = ph

        # HQ address
        if "Headquarters" not in info:
            addr = re.search(
                r"\d+\s+[A-Z][a-zA-Z\s]+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr)[,\s]+([A-Z][a-zA-Z\s,]+)",
                text
            )
            if addr:
                info["Headquarters"] = addr.group(0).strip()[:80]

        if info:
            break

    return info


# ── Main entry ────────────────────────────────────────────────────────────────

def get_company_info(company_name: str, linkedin_url: str = "", website: str = "") -> dict:
    """
    Returns dict with: Industry, Company Size, Headquarters, Phone
    """
    info = {"Industry": "", "Company Size": "", "Headquarters": "", "Phone": ""}

    # 1. Try LinkedIn about page
    if linkedin_url:
        li_info = _scrape_linkedin_about(linkedin_url)
        info.update({k: v for k, v in li_info.items() if v})

    # 2. DDG snippet if still missing fields
    missing = [k for k, v in info.items() if not v]
    if missing:
        ddg_info = _extract_from_snippet(company_name)
        for k in missing:
            if ddg_info.get(k):
                info[k] = ddg_info[k]

    # 3. Company website for phone/HQ
    if website and (not info["Phone"] or not info["Headquarters"]):
        web_info = _extract_from_website(website, company_name)
        for k in ["Phone", "Headquarters"]:
            if not info[k] and web_info.get(k):
                info[k] = web_info[k]

    return info
