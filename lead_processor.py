import re
import json
import logging
import pandas as pd
from pathlib import Path
from datetime import datetime

from config import TITLE_LEVEL_MAP, OUTPUT_COLUMNS, CHECKPOINT_DIR, CHECKPOINT_EVERY
from scraper import search_executives, get_company_linkedin, find_company_website
from email_finder import find_best_email, extract_email_from_text
from company_info import get_company_info

logger = logging.getLogger(__name__)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def detect_level(title: str) -> str:
    if not title:
        return ""
    t = title.lower().strip()
    for keyword, level in TITLE_LEVEL_MAP.items():
        # Use word-boundary matching for short acronyms to avoid false substrings
        # (e.g. "cto" inside "directors", "cfo" inside "officer")
        if len(keyword) <= 4 and re.search(r"\b" + re.escape(keyword) + r"\b", t):
            return level
        elif len(keyword) > 4 and keyword in t:
            return level
    if "director" in t:
        return "Director"
    if "manager" in t:
        return "Manager"
    if re.search(r"\bvp\b", t) or "vice president" in t:
        return "VP"
    if "partner" in t:
        return "Partner"
    return "Other"


def extract_domain(website: str) -> str:
    if not website:
        return ""
    d = website.lower().strip()
    d = d.replace("https://", "").replace("http://", "").replace("www.", "")
    return d.split("/")[0].strip()


# ─── Input Reader ──────────────────────────────────────────────────────────────

def read_company_input(filepath: str) -> list[dict]:
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {filepath}")

    df = pd.read_excel(filepath) if path.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(filepath)
    df.columns = [c.strip() for c in df.columns]

    # Normalize column names
    rename = {}
    for col in df.columns:
        cl = col.lower()
        if cl in ("company", "company name", "name", "firm", "firm name"):
            rename[col] = "company_name"
        elif cl in ("website", "url", "domain", "web"):
            rename[col] = "website"
        elif cl in ("country", "location", "region"):
            rename[col] = "country"
    df.rename(columns=rename, inplace=True)

    if "company_name" not in df.columns:
        raise ValueError("Input file must have a 'Company Name' column.")

    return df.fillna("").to_dict(orient="records")


# ─── Checkpoint System ─────────────────────────────────────────────────────────

def _checkpoint_path(label: str) -> Path:
    Path(CHECKPOINT_DIR).mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w]", "_", label)[:50]
    return Path(CHECKPOINT_DIR) / f"checkpoint_{safe}.json"


def load_checkpoint(label: str) -> dict:
    cp = _checkpoint_path(label)
    if cp.exists():
        with open(cp, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"done_companies": [], "leads": []}


def save_checkpoint(label: str, done_companies: list[str], leads: list[dict]):
    cp = _checkpoint_path(label)
    with open(cp, "w", encoding="utf-8") as f:
        json.dump({"done_companies": done_companies, "leads": leads}, f, ensure_ascii=False, indent=2)


def clear_checkpoint(label: str):
    cp = _checkpoint_path(label)
    if cp.exists():
        cp.unlink()


# ─── Core Processing ───────────────────────────────────────────────────────────

def process_company(company: dict, verify_emails: bool = True) -> list[dict]:
    company_name = company.get("company_name", "").strip()
    website = company.get("website", "").strip()

    if not company_name:
        return []

    # Find website if not provided
    if not website:
        website = find_company_website(company_name)

    domain = extract_domain(website)
    if not website and domain:
        website = f"https://www.{domain}"

    company_linkedin = get_company_linkedin(company_name)

    # Get company-level info
    co_info = get_company_info(company_name, linkedin_url=company_linkedin, website=website)
    industry    = co_info.get("Industry", "")
    co_size     = co_info.get("Company Size", "")
    headquarters = co_info.get("Headquarters", "")
    phone       = co_info.get("Phone", "")

    raw_execs = search_executives(company_name, website, domain)

    leads = []
    seen_people = set()

    for exec_data in raw_execs:
        first = exec_data.get("first_name", "").strip()
        last = exec_data.get("last_name", "").strip()
        title = exec_data.get("title", "").strip()
        linkedin = exec_data.get("linkedin", "").strip()
        email_hint = exec_data.get("email_hint", "").strip()

        if not first and not title:
            continue

        key = f"{first}|{last}|{title}"
        if key in seen_people:
            continue
        seen_people.add(key)

        level = detect_level(title)

        corporate_email, email_status = "", ""
        if email_hint:
            corporate_email = email_hint
            email_status = "Found"
        elif first and domain:
            corporate_email, email_status = find_best_email(first, last, domain, verify=verify_emails)

        leads.append({
            "Company Name": company_name,
            "Website": website,
            "Domain": domain,
            "Company LinkedIn": company_linkedin,
            "Industry": industry,
            "Company Size": co_size,
            "Headquarters": headquarters,
            "Phone": phone,
            "First Name": first,
            "Last Name": last,
            "Title": title,
            "Level": level,
            "Corporate Email": corporate_email,
            "Status": email_status,
            "LinkedIn": linkedin,
            "Personal Email": "",
            "Country": company.get("country", "").strip() or headquarters,
            "Source": exec_data.get("source", "LinkedIn Search"),
        })

    return leads


FAKE_NAME_WORDS = {
    # Company/org words
    "Lockheed", "Wikipedia", "Fortune", "Reuters", "Bloomberg", "Cobot",
    "Axiom", "Launches", "Raises", "Announces", "Joins", "Expands",
    "Invests", "Acquires", "Closes", "Opens", "Backed", "Funded",
    "Based", "Founded", "Series", "Round", "Stage", "Venture",
    "Capital", "Equity", "Fund", "Group", "Corp", "Inc", "Ltd",
    "Investment", "Investments", "Advisers", "Advisors", "Partners",
    "SoftBank", "Andreessen", "Lightspeed", "Sequoia", "Benchmark",
    # Title words used as names
    "Chief", "Executive", "Officer", "Managing", "General", "Partner",
    "Director", "Manager", "President", "Principal", "Development",
    "Operations", "Technology", "Financial", "Marketing", "Human",
    "Resources", "Information", "Security", "Product", "Revenue",
}


def _is_likely_real_person(first: str, last: str) -> bool:
    if not first or not last:
        return False
    if first in FAKE_NAME_WORDS or last in FAKE_NAME_WORDS:
        return False
    if len(first) < 2 or len(last) < 2:
        return False
    # Last name "My" likely means Malaysian LinkedIn URL, not a real surname
    if last.lower() in {"my", "de", "le", "la", "van", "von"} and len(last) <= 3:
        return False
    return True


def _deduplicate(leads: list[dict]) -> list[dict]:
    seen_name, seen_key, out = set(), set(), []
    for lead in leads:
        first = lead.get("First Name", "")
        last  = lead.get("Last Name", "")
        company = lead.get("Company Name", "")

        # Deduplicate by name+company (ignore duplicate titles)
        name_key = f"{first.lower()}|{last.lower()}|{company.lower()}"
        if name_key in seen_name:
            continue
        seen_name.add(name_key)

        url_key = lead.get("LinkedIn") or lead.get("Corporate Email")
        if url_key and url_key in seen_key:
            continue
        if url_key:
            seen_key.add(url_key)

        out.append(lead)
    return out


def _filter_quality(leads: list[dict]) -> list[dict]:
    """Keep leads with a real name AND (known level OR LinkedIn URL OR from Team Page)."""
    good = []
    for lead in leads:
        first = lead.get("First Name", "")
        last  = lead.get("Last Name", "")
        level = lead.get("Level", "")
        linkedin = lead.get("LinkedIn", "")
        source = lead.get("Source", "")

        if not _is_likely_real_person(first, last):
            continue
        # Team page results are already verified — trust them regardless of level
        if source == "Team Page":
            good.append(lead)
        elif level and level != "Other":
            good.append(lead)
        elif linkedin:
            good.append(lead)
    return good


# ─── Main Batch Runner ─────────────────────────────────────────────────────────

def process_all_companies(
    companies: list[dict],
    label: str = "run",
    verify_emails: bool = True,
    resume: bool = True,
) -> list[dict]:

    checkpoint = load_checkpoint(label) if resume else {"done_companies": [], "leads": []}
    done_set = set(checkpoint["done_companies"])
    all_leads = checkpoint["leads"]

    pending = [c for c in companies if c.get("company_name", "").strip() not in done_set]
    total = len(companies)
    already_done = len(done_set)

    if already_done > 0:
        print(f"  Resuming: {already_done} already done, {len(pending)} remaining.\n")

    for i, company in enumerate(pending, start=already_done + 1):
        name = company.get("company_name", "?").strip()
        pct = (i / total) * 100
        print(f"[{i}/{total}] ({pct:.1f}%)  {name}")

        try:
            leads = process_company(company, verify_emails=verify_emails)
            all_leads.extend(leads)
            done_set.add(name)
            print(f"         -> {len(leads)} leads found")
        except Exception as e:
            logger.warning(f"  Failed: {name} — {e}")
            done_set.add(name)

        # Save checkpoint every N companies
        if i % CHECKPOINT_EVERY == 0:
            save_checkpoint(label, list(done_set), all_leads)
            print(f"  [Checkpoint saved — {i}/{total} done, {len(all_leads)} leads so far]\n")

    # Final checkpoint
    save_checkpoint(label, list(done_set), all_leads)

    filtered = _filter_quality(all_leads)
    return _deduplicate(filtered)
