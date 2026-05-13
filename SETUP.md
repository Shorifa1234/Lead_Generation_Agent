# Lead Generation Automation - Setup Guide

## Step 1 — Install Python packages

```bash
pip install -r requirements.txt
```

---

## Step 2 — Get Apollo.io API Key

1. Go to [https://app.apollo.io/#/settings/integrations/api](https://app.apollo.io/#/settings/integrations/api)
2. Click **"Create new API Key"**
3. Copy the key
4. Open `.env` file and paste:
   ```
   APOLLO_API_KEY=paste_your_key_here
   ```

> **Free Plan**: Apollo gives 50 free email credits/month. Paid plans give thousands.

---

## Step 3 — Google Sheets Setup (Optional)

If you want results auto-uploaded to Google Sheets:

### 3a. Create a Google Cloud Project
1. Go to [https://console.cloud.google.com/](https://console.cloud.google.com/)
2. Click **"New Project"** → name it `lead-gen`
3. Click **"Create"**

### 3b. Enable Google Sheets + Drive APIs
1. Go to **APIs & Services → Library**
2. Search `Google Sheets API` → Enable it
3. Search `Google Drive API` → Enable it

### 3c. Create a Service Account
1. Go to **APIs & Services → Credentials**
2. Click **"+ Create Credentials" → Service Account**
3. Name: `lead-gen-bot` → Click **Done**
4. Click on the created service account
5. Go to **Keys** tab → **Add Key → Create new key → JSON**
6. Download the JSON file

### 3d. Save credentials
1. Create a `credentials/` folder in this project
2. Move the downloaded JSON file to `credentials/google_credentials.json`

### 3e. Update .env
```
GOOGLE_SHEETS_CREDS_FILE=credentials/google_credentials.json
GOOGLE_SHEETS_NAME=Lead Generation Results
```

---

## Step 4 — Run the automation

### Option A — Interactive mode (easy)
```bash
python main.py
```
It will ask for niche, country, and pages interactively.

### Option B — Command line arguments
```bash
# Basic usage
python main.py --niche "SaaS" --country "USA"

# More pages (more leads)
python main.py --niche "Fintech" --country "UK" --pages 8

# Skip Google Sheets
python main.py --niche "Healthcare" --no-sheets

# No country filter (global)
python main.py --niche "E-commerce"
```

---

## Output

- **Excel file**: saved in `output/` folder with timestamp in filename
  - Columns: Company Name, Website, Domain, Company LinkedIn, First Name, Last Name, Title, Level, Corporate Email, Status, LinkedIn, Personal Email, Country
  - Styled with colors, filters, frozen header row
- **Google Sheet**: new tab added each run with niche + timestamp

---

## Niche Examples

| Niche | Example Titles You'll Get |
|-------|--------------------------|
| SaaS | CEO, CTO, CPO at software companies |
| Fintech | CFO, CTO, COO at financial tech firms |
| Healthcare | CMO, CIO, Director at health companies |
| E-commerce | CMO, COO, Manager at online retail |
| Cybersecurity | CSO, CTO, Director at security firms |
| Real Estate | CEO, COO, Director at property firms |

---

## Level Mapping

| Level | Titles Detected |
|-------|----------------|
| CEO | CEO, Chief Executive, Founder, Owner, President |
| COO | COO, Chief Operating Officer |
| CFO | CFO, Chief Financial Officer |
| CTO | CTO, Chief Technology Officer |
| CIO | CIO, Chief Information Officer |
| CMO | CMO, Chief Marketing Officer |
| CHRO | CHRO, Chief HR Officer, Chief People Officer |
| CSO | CSO, Chief Security Officer |
| CPO | CPO, Chief Product Officer |
| Director | Director, Head of |
| Manager | Manager |
| VP | VP, Vice President |

---

## Troubleshooting

| Error | Fix |
|-------|-----|
| `APOLLO_API_KEY is missing` | Add key to `.env` file |
| `Invalid Apollo API key` | Check key in Apollo dashboard |
| `Google credentials not found` | Follow Step 3 above |
| `No leads found` | Try broader niche or remove country filter |
| `Rate limit hit` | Script auto-waits 60 seconds and retries |
