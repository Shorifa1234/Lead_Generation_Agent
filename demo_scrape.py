import requests
from bs4 import BeautifulSoup
import time

headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
BASE = "https://www.khoslaventures.com"

# Step 1: Get all team members from /team page
resp = requests.get(f"{BASE}/team", headers=headers, timeout=15)
soup = BeautifulSoup(resp.text, "lxml")

people = []
seen = set()
for a in soup.find_all("a", href=True):
    href = a["href"]
    if "/team/" not in href:
        continue
    name_el = a.find(["h2","h3","h4","h5","strong","p","span"]) or a
    name = name_el.get_text(strip=True)
    parts = name.split()
    if not (2 <= len(parts) <= 4 and all(p[0].isupper() for p in parts if p)):
        continue
    if name in seen:
        continue
    seen.add(name)
    people.append({"name": name, "profile_url": BASE + href if href.startswith("/") else href})

print(f"Step 1: Found {len(people)} team members\n")

# Step 2: Visit each profile to get title + LinkedIn
print("Step 2: Getting titles from individual profiles...\n")
print(f"{'First':<15} {'Last':<20} {'Title':<35} {'LinkedIn'}")
print("-" * 100)

for p in people[:10]:  # demo: first 10 only
    try:
        r2 = requests.get(p["profile_url"], headers=headers, timeout=10)
        s2 = BeautifulSoup(r2.text, "lxml")

        # Title: usually in h2, h3, or meta description
        title = ""
        for t in s2.find_all(["h2","h3","h4","p","span"]):
            txt = t.get_text(strip=True)
            if any(kw in txt.lower() for kw in ["partner","director","manager","investor","principal","ceo","cto","cfo","vp","vice"]):
                if len(txt) < 60 and p["name"].split()[0].lower() not in txt.lower():
                    title = txt
                    break

        # LinkedIn link
        linkedin = ""
        for a in s2.find_all("a", href=True):
            if "linkedin.com/in/" in a["href"]:
                linkedin = a["href"].split("?")[0]
                break

        parts = p["name"].split()
        first = parts[0]
        last = " ".join(parts[1:])
        print(f"{first:<15} {last:<20} {title:<35} {linkedin}")
        time.sleep(1)
    except Exception as e:
        print(f"  Error: {p['name']} - {e}")
