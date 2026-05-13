import re
import time
import random
import logging
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

try:
    from ddgs import DDGS
    _ddgs_available = True
except ImportError:
    _ddgs_available = False

from config import REQUEST_DELAY_MIN, REQUEST_DELAY_MAX

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

TEAM_PAGE_SLUGS = [
    "/team", "/about/team", "/people", "/about/people",
    "/our-team", "/about-us/team", "/leadership", "/about/leadership",
    "/partners", "/about/partners", "/staff", "/management",
]

TARGET_LEVELS = {
    "managing partner", "general partner", "founding partner", "senior partner",
    "partner", "managing director", "investment director", "principal",
    "chief executive officer", "ceo", "chief investment officer", "cio",
    "chief operating officer", "coo", "chief financial officer", "cfo",
    "chief technology officer", "cto", "chief marketing officer", "cmo",
    "vice president", "vp", "director", "manager",
    "portfolio manager", "investment manager", "fund manager",
}

SKIP_DOMAINS = {
    "linkedin.com", "crunchbase.com", "bloomberg.com", "pitchbook.com",
    "twitter.com", "x.com", "facebook.com", "instagram.com",
    "wikipedia.org", "zoominfo.com", "forbes.com", "techcrunch.com",
    "wsj.com", "ft.com", "reuters.com", "businesswire.com",
    "angel.co", "wellfound.com", "glassdoor.com", "google.com",
    "signalhire.com", "rocketreach.com", "apollo.io", "hunter.io",
    "contactout.com", "lusha.com", "slintel.com", "clearbit.com",
    "owler.com", "dnb.com", "hoovers.com", "opencorporates.com",
}

# Words that are NOT person names (locations, UI elements, org words)
LOCATION_WORDS = {
    "New", "York", "London", "Paris", "Tokyo", "Berlin", "Sydney",
    "Boston", "Chicago", "Dallas", "Miami", "Seattle", "Austin",
    "Angeles", "Francisco", "Singapore", "Dubai", "Mumbai", "Delhi",
    "North", "South", "East", "West", "United", "States", "Kingdom",
    "Bay", "Area", "Silicon", "Valley", "Park", "Street", "Avenue",
    # UI / navigation elements
    "Menu", "User", "Power", "Skip", "Search", "Home", "More", "Next",
    "Back", "Close", "Open", "View", "Load", "Page", "Site", "Link",
    # Generic org words
    "Fund", "Group", "Corp", "Team", "Portfolio", "About", "Contact",
}


def _sleep():
    time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))


def _get(url: str, timeout: int = 15) -> requests.Response | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if resp.status_code == 200:
            return resp
    except Exception as e:
        logger.debug(f"GET {url} failed: {e}")
    return None


def _ddg_search(query: str, max_results: int = 10) -> list[dict]:
    if not _ddgs_available:
        return []
    try:
        with DDGS() as ddgs:
            raw = list(ddgs.text(query, max_results=max_results))
        return [{"title": r.get("title",""), "url": r.get("href",""), "snippet": r.get("body","")} for r in raw]
    except Exception as e:
        logger.debug(f"DDG search error: {e}")
        return []


# ─── Company Website ───────────────────────────────────────────────────────────

def _name_keywords(company_name: str) -> list[str]:
    """Extract meaningful keywords from company name."""
    generic = {
        "investment", "investments", "advisers", "advisors", "ventures",
        "capital", "management", "partners", "group", "fund", "asset",
        "global", "the", "of", "and", "inc", "ltd", "llc", "co",
    }
    words = re.split(r"\W+", company_name.lower())
    return [w for w in words if w not in generic and len(w) > 2]


def _domain_matches_company(domain: str, company_name: str) -> bool:
    domain_clean = domain.replace("www.", "").split(".")[0].lower()
    keywords = _name_keywords(company_name)
    return any(kw in domain_clean for kw in keywords)


def _try_domain(domain: str, company_name: str = "") -> bool:
    """Check if domain is live AND mentions the company name on its homepage."""
    for scheme in ("https", "http"):
        try:
            r = requests.get(f"{scheme}://{domain}", headers=HEADERS, timeout=6, allow_redirects=True)
            if r.status_code >= 400:
                continue
            if not company_name:
                return True
            # Verify company name appears on the page
            keywords = _name_keywords(company_name)
            page_text = r.text.lower()
            if any(kw in page_text for kw in keywords):
                return True
        except Exception:
            continue
    return False


def _construct_candidate_domains(company_name: str) -> list[str]:
    """Build likely domain candidates from the company name."""
    keywords = _name_keywords(company_name)
    if not keywords:
        return []

    candidates = []
    # e.g. "Khosla Ventures" → khoslaventures.com, khoslaventures.com
    joined = "".join(keywords)
    candidates.append(f"{joined}.com")

    # e.g. first keyword alone: khosla.com, softbank.com
    candidates.append(f"{keywords[0]}.com")

    # e.g. "Khosla Ventures" → khosla-ventures.com
    if len(keywords) >= 2:
        candidates.append(f"{'-'.join(keywords[:2])}.com")
        candidates.append(f"{''.join(keywords[:2])}.vc")
        candidates.append(f"{''.join(keywords[:2])}.io")

    # first keyword with common TLDs
    candidates.append(f"{keywords[0]}.vc")
    candidates.append(f"{keywords[0]}.io")

    return candidates


def find_company_website(company_name: str) -> str:
    # Step 1: try constructed domains first (most reliable)
    for domain in _construct_candidate_domains(company_name):
        if _try_domain(domain, company_name):
            return f"https://{domain}"
        time.sleep(0.3)

    # Step 2: DDG search, but ONLY accept if domain matches company keywords
    query = f'"{company_name}" official website'
    results = _ddg_search(query, max_results=10)
    _sleep()

    for r in results:
        url = r.get("url", "")
        if not url.startswith("http"):
            continue
        domain = url.replace("https://", "").replace("http://", "").split("/")[0].lower()
        if any(skip in domain for skip in SKIP_DOMAINS):
            continue
        if _domain_matches_company(domain, company_name):
            return f"https://{domain}"

    return ""


# ─── Company LinkedIn ──────────────────────────────────────────────────────────

def get_company_linkedin(company_name: str) -> str:
    query = f'"{company_name}" site:linkedin.com/company'
    results = _ddg_search(query, max_results=5)
    _sleep()
    for r in results:
        url = r.get("url", "")
        if "linkedin.com/company/" in url:
            return url.split("?")[0].rstrip("/")
    return ""


# ─── Team Page Scraping ────────────────────────────────────────────────────────

def _extract_title_from_text(text: str) -> str:
    patterns = [
        r"(Managing\s+Partner|General\s+Partner|Founding\s+Partner|Senior\s+Partner)",
        r"(Managing\s+Director|Investment\s+Director)",
        r"(Chief\s+(?:Executive|Investment|Operating|Financial|Technology|Marketing|Information)\s+Officer)",
        r"\b(CEO|COO|CFO|CTO|CIO|CMO|CHRO|CSO|CPO)\b",
        r"(Portfolio\s+Manager|Investment\s+Manager|Fund\s+Manager)",
        r"(Vice\s+President|VP\s+of\s+\w+)",
        r"\b(Partner|Principal|Director|Manager)\b",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


def _is_target_title(title: str) -> bool:
    t = title.lower().strip()
    return any(lvl in t for lvl in TARGET_LEVELS)


def _scrape_team_page(url: str) -> list[dict]:
    resp = _get(url)
    if not resp:
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    people = []

    # Strategy 1: section-title + member-name pattern (e.g. Khosla Ventures)
    # Walks all elements in DOM order; tracks current section as the title
    SECTION_TITLE_CLASSES = [
        "category-section-title", "section-title", "team-section-title",
        "group-title", "department-title", "team-category",
    ]
    MEMBER_NAME_CLASSES = [
        "team-member-name", "member-name", "person-name",
        "profile-name", "staff-name",
    ]
    current_section = ""
    for el in soup.find_all(True):
        cls = " ".join(el.get("class", []))
        if any(sc in cls for sc in SECTION_TITLE_CLASSES):
            current_section = el.get_text(strip=True)
            continue
        if any(mc in cls for mc in MEMBER_NAME_CLASSES):
            name_text = el.get_text(strip=True)
            if not _looks_like_name(name_text):
                continue
            # Look for LinkedIn in nearest ancestor container
            linkedin = ""
            container = el.find_parent(["div", "li", "article", "section"])
            if container:
                for a in container.find_all("a", href=True):
                    if "linkedin.com/in/" in a["href"]:
                        linkedin = a["href"].split("?")[0].rstrip("/")
                        break
            parts = name_text.strip().split()
            first = parts[0]
            last = " ".join(parts[1:])
            title = current_section if current_section and current_section not in ("Team", "People", "Staff", "Leadership") else ""
            people.append({"first_name": first, "last_name": last, "title": title, "linkedin": linkedin, "email_hint": "", "source": "Team Page"})
    if people:
        return people

    # Strategy 2: explicit card selectors with name + title extraction
    card_selectors = [
        "div.team-member", "div.person", "div.member", "div.staff",
        "div.partner", "article.person", "li.team-member", "li.person",
        "div[class*='team']", "div[class*='person']", "div[class*='member']",
        "div[class*='partner']", "div[class*='people']",
    ]
    for sel in card_selectors:
        cards = soup.select(sel)
        if len(cards) >= 2:
            for card in cards:
                name_el = card.find(re.compile(r"^h[1-6]$")) or card.find(["strong", "b"])
                title_el = card.find(["p", "span", "div"], class_=re.compile(r"title|role|position|job", re.I))
                if not title_el:
                    all_p = card.find_all(["p", "span"])
                    title_el = all_p[0] if all_p else None

                name_text = name_el.get_text(strip=True) if name_el else ""
                title_text = title_el.get_text(strip=True) if title_el else ""

                if name_text and _looks_like_name(name_text):
                    parts = name_text.strip().split()
                    first = parts[0] if parts else ""
                    last = " ".join(parts[1:]) if len(parts) > 1 else ""
                    title = _extract_title_from_text(title_text) or title_text[:60]
                    # Also grab LinkedIn from card
                    linkedin = ""
                    for a in card.find_all("a", href=True):
                        if "linkedin.com/in/" in a["href"]:
                            linkedin = a["href"].split("?")[0].rstrip("/")
                            break
                    if first and last:
                        people.append({"first_name": first, "last_name": last, "title": title, "linkedin": linkedin, "email_hint": "", "source": "Team Page"})
            if people:
                return people

    # Strategy 3: headings that look like names with adjacent title text
    for tag in soup.find_all(re.compile(r"^h[2-5]$")):
        name_text = tag.get_text(strip=True)
        if not _looks_like_name(name_text):
            continue
        sibling = tag.find_next_sibling()
        title_text = sibling.get_text(strip=True) if sibling else ""
        if not title_text:
            parent = tag.parent
            all_text = parent.get_text(separator="\n", strip=True)
            lines = [line.strip() for line in all_text.split("\n") if line.strip()]
            idx = next((i for i, line in enumerate(lines) if name_text in line), -1)
            title_text = lines[idx + 1] if idx >= 0 and idx + 1 < len(lines) else ""

        parts = name_text.strip().split()
        first = parts[0] if parts else ""
        last = " ".join(parts[1:]) if len(parts) > 1 else ""
        title = _extract_title_from_text(title_text) or ""
        if first and last:
            people.append({"first_name": first, "last_name": last, "title": title, "linkedin": "", "email_hint": "", "source": "Team Page"})

    return people


def _looks_like_name(text: str) -> bool:
    text = text.strip()
    if len(text) > 45 or len(text) < 4:
        return False
    parts = text.split()
    if len(parts) < 2 or len(parts) > 4:
        return False
    for part in parts:
        if not re.match(r"^[A-Z][a-zA-Z\-']{1,20}$", part):
            return False
        if part.lower() in {"the", "and", "for", "from", "with", "about"}:
            return False
        if part in LOCATION_WORDS:
            return False
    # Last name must be at least 2 chars
    if len(parts[-1]) < 2:
        return False
    return True


def _find_team_page(base_url: str) -> tuple[str, list[dict]]:
    for slug in TEAM_PAGE_SLUGS:
        url = base_url.rstrip("/") + slug
        resp = _get(url, timeout=10)
        if resp:
            people = _scrape_team_page(resp.url if resp.url else url)
            if people:
                return url, people
        time.sleep(0.5)
    return "", []


# ─── LinkedIn Fallback ─────────────────────────────────────────────────────────

def _is_current_employee(text: str, company_name: str) -> bool:
    """
    Return True only if the snippet suggests the person
    CURRENTLY works at this company (not former/ex/left).
    """
    text_lower = text.lower()
    company_lower = company_name.lower()

    # Reject if any "former/ex/left" language near company name
    former_patterns = [
        r"former\s+\w+\s+at\s+" + re.escape(company_lower),
        r"ex[\-\s]\w+\s+at\s+" + re.escape(company_lower),
        r"previously\s+at\s+" + re.escape(company_lower),
        r"left\s+" + re.escape(company_lower),
        r"departed\s+" + re.escape(company_lower),
        r"formerly\s+(?:of\s+|at\s+)?" + re.escape(company_lower),
    ]
    for pat in former_patterns:
        if re.search(pat, text_lower):
            return False

    # Accept if title + "at Company" pattern present (current role)
    current_patterns = [
        r"(?:managing\s+partner|general\s+partner|partner|director|principal"
        r"|ceo|cto|cfo|cio|cmo|coo|vp|vice\s+president|manager)"
        r"\s+at\s+" + re.escape(company_lower),
        re.escape(company_lower) + r"\s*[·|\-]\s*(?:managing\s+partner|partner|director|ceo|cto)",
    ]
    for pat in current_patterns:
        if re.search(pat, text_lower):
            return True

    if company_lower in text_lower:
        return True

    return False


def verify_person_at_company(first: str, last: str, company_name: str) -> bool:
    """
    Verification search: '[Company] [First Last] linkedin'
    Returns True if top result confirms person currently at company.
    Returns False if top result shows them at a DIFFERENT company.
    """
    query = f'"{company_name}" "{first} {last}" linkedin'
    results = _ddg_search(query, max_results=3)
    _sleep()

    if not results:
        return True  # can't verify, give benefit of doubt

    top = results[0]
    text = f"{top['title']} {top['snippet']}".lower()
    company_lower = company_name.lower()
    keywords = _name_keywords(company_name)

    # Top result must mention the target company
    if not any(kw in text for kw in keywords):
        return False  # top result is about a different company entirely

    # Reject if former/ex language
    former_words = ["former", "ex-", "previously", "left ", "departed", "formerly"]
    for fw in former_words:
        if fw in text and company_lower in text:
            return False

    return True


def _search_linkedin_people(company_name: str) -> list[dict]:
    found = []
    seen = set()

    queries = [
        f'"{company_name}" "Managing Partner" OR "General Partner" site:linkedin.com/in',
        f'"{company_name}" "CEO" OR "CIO" OR "CFO" OR "CTO" site:linkedin.com/in',
        f'"{company_name}" "Partner" OR "Principal" OR "Director" site:linkedin.com/in',
    ]

    name_pattern = re.compile(
        r"([A-Z][a-z]{1,20})\s+([A-Z][a-z]{1,20})"
        r".*?"
        r"(Managing\s+Partner|General\s+Partner|Founding\s+Partner|Senior\s+Partner"
        r"|Managing\s+Director|Chief\s+\w+\s+Officer|CEO|COO|CFO|CTO|CIO|CMO"
        r"|Partner|Principal|Director|Manager|Vice\s+President|VP)",
        re.IGNORECASE,
    )

    for query in queries:
        results = _ddg_search(query, max_results=10)
        _sleep()
        for r in results:
            url = r.get("url", "")
            text = f"{r['title']} {r['snippet']}"

            if "linkedin.com/in/" not in url:
                continue

            # ── KEY CHECK: skip if person no longer at this company ──
            if not _is_current_employee(text, company_name):
                continue

            linkedin_url = url.split("?")[0].rstrip("/")

            m = name_pattern.search(text)
            if m:
                first, last, title = m.group(1), m.group(2), m.group(3)
            else:
                slug = linkedin_url.split("/in/")[-1].rstrip("/")
                slug = re.sub(r"-\d+$", "", slug)
                parts = slug.split("-")
                if len(parts) >= 2:
                    first = parts[0].capitalize()
                    last = parts[1].capitalize()
                    title = _extract_title_from_text(text)
                else:
                    continue

            if not _looks_like_name(f"{first} {last}"):
                continue

            key = f"{first.lower()}|{last.lower()}"
            if key in seen:
                for p in found:
                    if p["first_name"].lower() == first.lower() and p["last_name"].lower() == last.lower():
                        if not p["linkedin"]:
                            p["linkedin"] = linkedin_url
                continue

            seen.add(key)

            email_match = re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text, re.IGNORECASE)
            found.append({
                "first_name": first,
                "last_name": last,
                "title": title.strip(),
                "linkedin": linkedin_url,
                "email_hint": email_match.group(0).lower() if email_match else "",
                "source": "LinkedIn Search",
            })

    return found


# ─── Main Entry ────────────────────────────────────────────────────────────────

def search_executives(company_name: str, website: str = "", domain: str = "") -> list[dict]:
    """
    1. Try company Team page first (most accurate names)
    2. Fall back to LinkedIn search via DDG
    """
    people = []

    # Step 1: scrape team page
    if website:
        _, people = _find_team_page(website)
        if people:
            print(f"         (team page: {len(people)} people found)")

    # Step 2: LinkedIn search fallback (or supplement)
    if len(people) < 3:
        li_people = _search_linkedin_people(company_name)
        # Merge: add LinkedIn URLs to team page results, add new people
        existing_names = {f"{p['first_name'].lower()}|{p['last_name'].lower()}" for p in people}
        for p in li_people:
            key = f"{p['first_name'].lower()}|{p['last_name'].lower()}"
            if key not in existing_names:
                people.append(p)
                existing_names.add(key)
            else:
                # attach LinkedIn URL to existing entry
                for ep in people:
                    if ep["first_name"].lower() == p["first_name"].lower() and ep["last_name"].lower() == p["last_name"].lower():
                        if not ep.get("linkedin"):
                            ep["linkedin"] = p["linkedin"]

    return people
