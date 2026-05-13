import requests
import time
import logging
from config import APOLLO_API_KEY, APOLLO_BASE_URL, TARGET_TITLES, TARGET_SENIORITIES

logger = logging.getLogger(__name__)


class ApolloClient:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or APOLLO_API_KEY
        if not self.api_key:
            raise ValueError("Apollo API key is missing. Set APOLLO_API_KEY in your .env file.")
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "X-Api-Key": self.api_key,
        })

    def _post(self, endpoint: str, payload: dict) -> dict:
        url = f"{APOLLO_BASE_URL}/{endpoint}"
        try:
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if response.status_code == 422:
                logger.error(f"Apollo API validation error: {response.text}")
            elif response.status_code == 401:
                raise ValueError("Invalid Apollo API key. Please check your .env file.")
            elif response.status_code == 429:
                logger.warning("Apollo rate limit hit. Waiting 60 seconds...")
                time.sleep(60)
                return self._post(endpoint, payload)
            else:
                logger.error(f"Apollo API error {response.status_code}: {response.text}")
            raise
        except requests.exceptions.Timeout:
            logger.error("Apollo API request timed out.")
            raise

    def search_people(
        self,
        niche: str,
        country: str = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict:
        payload = {
            "q_keywords": niche,
            "person_titles": TARGET_TITLES,
            "person_seniorities": TARGET_SENIORITIES,
            "page": page,
            "per_page": per_page,
            "contact_email_status": ["verified", "guessed"],
        }

        if country:
            payload["person_locations"] = [country]

        return self._post("mixed_people/search", payload)

    def enrich_person(self, person_id: str) -> dict:
        payload = {"id": person_id, "reveal_personal_emails": True}
        return self._post("people/match", payload)

    def get_all_leads(
        self,
        niche: str,
        country: str = None,
        max_pages: int = 10,
        delay: float = 1.5,
    ) -> list[dict]:
        all_people = []
        page = 1

        print(f"\nSearching Apollo for: '{niche}'" + (f" in {country}" if country else "") + "...")

        while page <= max_pages:
            print(f"  Fetching page {page}/{max_pages}...", end="\r")
            data = self.search_people(niche, country, page=page, per_page=100)

            people = data.get("people", [])
            if not people:
                print(f"\n  No more results after page {page - 1}.")
                break

            all_people.extend(people)

            pagination = data.get("pagination", {})
            total_pages = pagination.get("total_pages", 1)
            total_entries = pagination.get("total_entries", 0)

            if page == 1:
                print(f"\n  Found ~{total_entries} total leads across {total_pages} pages.")

            if page >= total_pages:
                break

            page += 1
            time.sleep(delay)

        print(f"  Retrieved {len(all_people)} leads total.\n")
        return all_people
