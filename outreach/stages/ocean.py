"""
Stage 1: Ocean.io — seed domain → list of lookalike company domains.

API docs  : https://ocean.io/docs
Auth      : Authorization: Bearer {api_key}
Base URL  : https://api.ocean.io

ASSUMPTIONS — verify these against the live docs before running:
  • Endpoint: POST /v2/search
  • Request body uses "similar_to.domain" to trigger the lookalike query
  • Response has a top-level "hits" (or "companies" / "data") array
  • Each hit exposes "domain" and optionally "name", "industry", "employee_count"

If the endpoint or field names differ, adjust _ENDPOINT, the request body inside
find_lookalikes(), and the field extraction in _parse_company().  The interface
(find_lookalikes returns List[Company]) stays the same regardless.
"""
import logging
from typing import List, Optional

from outreach.http import APIError, HTTPClient, RateLimiter
from outreach.models import Company
import outreach.config as cfg

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.ocean.io"
_ENDPOINT = "/v2/search"          # TODO: verify in Ocean.io docs


def _client() -> HTTPClient:
    return HTTPClient(
        base_url=_BASE_URL,
        headers={
            "Authorization": f"Bearer {cfg.OCEAN_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        rate_limiter=RateLimiter(cfg.OCEAN_RATE_LIMIT),
    )


def _normalise_domain(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip().lower()
    for prefix in ("https://", "http://", "www."):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    return raw.split("/")[0].strip()


def _parse_company(item: dict) -> Optional[Company]:
    domain = _normalise_domain(
        item.get("domain") or item.get("website") or item.get("website_url", "")
    )
    if not domain:
        return None
    return Company(
        domain=domain,
        name=item.get("name") or item.get("company_name"),
        industry=item.get("industry") or item.get("sector"),
        employee_count=item.get("employee_count") or item.get("headcount"),
        location=(
            item.get("location")
            or item.get("hq_location")
            or (item.get("hq") or {}).get("city")
        ),
    )


def find_lookalikes(seed_domain: str) -> List[Company]:
    """Return up to OCEAN_MAX_COMPANIES companies similar to seed_domain."""
    client = _client()
    companies: List[Company] = []
    seen: set = set()

    # ASSUMPTION: request body shape — adjust to match actual Ocean.io API contract
    payload = {
        "query": {
            "similar_to": {"domain": seed_domain},
        },
        "size": cfg.OCEAN_MAX_COMPANIES,
        "fields": ["name", "domain", "industry", "employee_count", "location", "hq"],
    }

    resp = client.post(_ENDPOINT, json=payload)

    # ASSUMPTION: response key for the results array
    # Ocean.io may use "hits", "companies", "results", or "data"
    raw = (
        resp.get("hits")
        or resp.get("companies")
        or resp.get("results")
        or resp.get("data")
        or []
    )

    for item in raw:
        company = _parse_company(item)
        if not company:
            continue
        if company.domain in seen or company.domain == seed_domain:
            continue
        seen.add(company.domain)
        companies.append(company)
        if len(companies) >= cfg.OCEAN_MAX_COMPANIES:
            break

    logger.info("[Stage 1] %d lookalike companies found for %s", len(companies), seed_domain)
    return companies
