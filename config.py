import os
from dotenv import load_dotenv

load_dotenv()

# --- Google Sheets (optional) ---
GOOGLE_SHEETS_CREDS_FILE = os.getenv("GOOGLE_SHEETS_CREDS_FILE", "credentials/google_credentials.json")
GOOGLE_SHEETS_NAME = os.getenv("GOOGLE_SHEETS_NAME", "Lead Generation Results")

# --- Directories ---
OUTPUT_DIR = "output"
INPUT_DIR = "input"
CHECKPOINT_DIR = "checkpoints"

# --- Scraper Settings ---
REQUEST_DELAY_MIN = 3.0   # min seconds between Google requests
REQUEST_DELAY_MAX = 6.0   # max seconds between Google requests
CHECKPOINT_EVERY = 10     # save progress every N companies

# --- Target titles for INVESTOR / VC firms ---
TARGET_TITLES = [
    # C-Suite
    "CEO", "Chief Executive Officer",
    "CIO", "Chief Investment Officer",
    "COO", "Chief Operating Officer",
    "CFO", "Chief Financial Officer",
    "CTO", "Chief Technology Officer",
    "CMO", "Chief Marketing Officer",
    # Partners
    "Managing Partner", "General Partner", "Partner",
    "Founding Partner", "Senior Partner", "Limited Partner",
    # Directors / Managers
    "Managing Director", "Director", "Investment Director",
    "Portfolio Manager", "Investment Manager", "Fund Manager",
    # Other investor roles
    "Principal", "Vice President", "VP",
    "Head of", "Founder", "Co-Founder",
]

# Title → Level mapping
TITLE_LEVEL_MAP = {
    # CEO variants
    "chief executive officer": "CEO", "ceo": "CEO",
    "founder": "CEO", "co-founder": "CEO", "co founder": "CEO",
    "owner": "CEO", "president": "CEO",
    # COO
    "chief operating officer": "COO", "coo": "COO",
    # CFO
    "chief financial officer": "CFO", "cfo": "CFO",
    # CTO
    "chief technology officer": "CTO", "cto": "CTO",
    # CIO
    "chief investment officer": "CIO", "cio": "CIO",
    "chief information officer": "CIO",
    # CMO
    "chief marketing officer": "CMO", "cmo": "CMO",
    # CHRO
    "chief human resources officer": "CHRO", "chro": "CHRO",
    "chief people officer": "CHRO",
    # CSO / CPO / CRO
    "chief security officer": "CSO", "cso": "CSO",
    "chief product officer": "CPO", "cpo": "CPO",
    "chief revenue officer": "CRO", "cro": "CRO",
    # Partners (investor-specific)
    "managing partner": "Managing Partner",
    "general partner": "General Partner",
    "founding partner": "Managing Partner",
    "senior partner": "Managing Partner",
    "partner": "Partner",
    # Directors
    "managing director": "Director",
    "investment director": "Director",
    "portfolio manager": "Manager",
    "investment manager": "Manager",
    "fund manager": "Manager",
    "director": "Director",
    "head of": "Director",
    "principal": "Director",
    # VP / Manager
    "vice president": "VP", "vp": "VP",
    "manager": "Manager",
    # VC team page section names
    "managing directors": "Director",
    "investors": "Partner",
    "operators": "Partner",
    "venture partners": "Partner",
    "advisors": "Partner",
    "advisers": "Partner",
}

# Email patterns
EMAIL_PATTERNS = [
    "{f}.{l}@{d}",
    "{f}{l}@{d}",
    "{f}@{d}",
    "{f[0]}{l}@{d}",
    "{f[0]}.{l}@{d}",
    "{f}{l[0]}@{d}",
    "{l}.{f}@{d}",
    "{l}{f[0]}@{d}",
    "{l}@{d}",
]

# Output columns
OUTPUT_COLUMNS = [
    "Company Name",
    "Website",
    "Domain",
    "Company LinkedIn",
    "Industry",
    "Company Size",
    "Headquarters",
    "Phone",
    "First Name",
    "Last Name",
    "Title",
    "Level",
    "Corporate Email",
    "Status",
    "LinkedIn",
    "Personal Email",
    "Country",
    "Source",
]
