"""
Stage 1 (alternative): Apollo.io — seed domain -> lookalike company domains.

Uses the People Search endpoint (available on free plan) to:
  1. Find employees of the seed company -> extract its industry + size.
  2. Search for people at other companies in the same industry + size range.
  3. Deduplicate by company domain -> return as lookalike list.

API docs  : https://docs.apollo.io/reference/people-search
Auth      : X-Api-Key header
Endpoint  : POST /api/v1/mixed_people/search  (free plan accessible)
"""
import logging
from typing import List, Optional

from outreach.http import HTTPClient, RateLimiter
from outreach.models import Company
import outreach.config as cfg

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.apollo.io"
_RATE = 0.5


def _client() -> HTTPClient:
    return HTTPClient(
        base_url=_BASE_URL,
        headers={
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "X-Api-Key": cfg.APOLLO_API_KEY,
        },
        rate_limiter=RateLimiter(_RATE),
    )


def _normalise_domain(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip().lower()
    for prefix in ("https://", "http://", "www."):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    return raw.split("/")[0].strip()


def _employee_bucket(count: Optional[int]) -> List[str]:
    if not count:
        return []
    for lo, hi, label in [
        (1,    10,    "1,10"),
        (11,   50,    "11,50"),
        (51,   200,   "51,200"),
        (201,  500,   "201,500"),
        (501,  1000,  "501,1000"),
        (1001, 5000,  "1001,5000"),
        (5001, 10000, "5001,10000"),
    ]:
        if lo <= count <= hi:
            return [label]
    return ["10001,1000000"]


def _people_search(client: HTTPClient, payload: dict) -> list:
    resp = client.post("/api/v1/mixed_people/search", json=payload)
    return resp.get("people") or []


def _org_from_person(person: dict) -> dict:
    """Extract the organisation object from a person record."""
    return person.get("organization") or person.get("company") or {}


def find_lookalikes(seed_domain: str) -> List[Company]:
    """Return lookalike companies using Apollo People Search (free plan)."""
    client = _client()

    # Step 1: look up seed company attributes via its employees
    logger.info("[Stage 1] Looking up seed company via Apollo People Search: %s", seed_domain)
    seed_people = _people_search(client, {
        "organization_domains": [seed_domain],
        "per_page": 5,
    })

    seed_org: dict = {}
    for p in seed_people:
        seed_org = _org_from_person(p)
        if seed_org:
            break

    if not seed_org:
        logger.warning("[Stage 1] Could not find seed company in Apollo — results will be broad")

    tag_ids = seed_org.get("industry_tag_ids") or seed_org.get("industry_tag_id") or []
    if isinstance(tag_ids, str):
        tag_ids = [tag_ids]

    emp_count = seed_org.get("estimated_num_employees") or seed_org.get("employee_count")
    emp_ranges = _employee_bucket(emp_count)

    logger.debug("[Stage 1] Seed: tags=%s  employees=%s  ranges=%s", tag_ids, emp_count, emp_ranges)

    # Step 2: find people at other companies in same industry + size
    lookalike_people = _people_search(client, {
        "organization_industry_tag_ids": tag_ids,
        "organization_num_employees_ranges": emp_ranges,
        "not_organization_domains": [seed_domain],
        "per_page": min(100, (cfg.OCEAN_MAX_COMPANIES + 5) * 8),
    })

    # Step 3: deduplicate by company domain
    companies: List[Company] = []
    seen: set = set()

    for person in lookalike_people:
        org = _org_from_person(person)
        domain = _normalise_domain(org.get("primary_domain") or org.get("website_url") or "")
        if not domain or domain in seen or domain == seed_domain:
            continue
        seen.add(domain)
        companies.append(Company(
            domain=domain,
            name=org.get("name"),
            industry=org.get("industry"),
            employee_count=org.get("estimated_num_employees") or org.get("employee_count"),
            location=org.get("city") or org.get("country"),
        ))
        if len(companies) >= cfg.OCEAN_MAX_COMPANIES:
            break

    logger.info("[Stage 1] %d lookalike companies found for %s", len(companies), seed_domain)
    return companies
