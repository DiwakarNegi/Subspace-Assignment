"""
Stage 2: Prospeo — company domain -> decision-maker contacts + verified emails.

Two-step API:
  Step 1: POST /search-person       -- find people at a domain (no email, 1 credit/page of 25)
  Step 2: POST /bulk-enrich-person  -- enrich person_ids for verified email (1 credit/person)

IMPORTANT: bulk-enrich has a strict rate limit — call it ONCE for ALL companies combined,
not once per company. pipeline.py handles this by collecting all candidates first.

API docs : https://prospeo.io/api-docs
Auth     : X-KEY header
"""
import logging
from typing import Dict, List, Tuple

from outreach.http import HTTPClient, RateLimiter
from outreach.models import Company, Contact
import outreach.config as cfg

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.prospeo.io"

# (person_id, person_dict_from_search, Company)
Candidate = Tuple[str, dict, Company]


def _client() -> HTTPClient:
    # backoff_factor=4 gives waits of 4s, 8s, 16s, 32s, 64s on 429 retries.
    # Prospeo's rate limit window appears to be ~60s, so this handles it automatically.
    return HTTPClient(
        base_url=_BASE_URL,
        headers={
            "X-KEY": cfg.PROSPEO_API_KEY,
            "Content-Type": "application/json",
        },
        rate_limiter=RateLimiter(cfg.PROSPEO_RATE_LIMIT),
        max_retries=5,
        backoff_factor=4.0,
    )


def _is_decision_maker(title: str) -> bool:
    if not title:
        return False
    return any(kw in title.lower() for kw in cfg.DECISION_MAKER_TITLES)


# ── Phase A: search (one call per company) ────────────────────────────────────

def search_candidates(company: Company) -> List[Candidate]:
    """
    Search for decision-makers at company.domain.
    Returns (person_id, person_dict, company) tuples — no email yet.
    Fetches at most 2 pages (50 people, 2 credits) per company.
    """
    client = _client()
    candidates: List[Candidate] = []

    for page in range(1, 3):
        resp = client.post("/search-person", json={
            "page": page,
            "filters": {
                "company": {"websites": {"include": [company.domain]}}
            },
        })

        if resp.get("error"):
            logger.warning("[Stage 2] /search-person error for %s (page %d): %s",
                           company.domain, page, resp.get("error_code", ""))
            break

        results = resp.get("results") or []
        for item in results:
            person = item.get("person") or {}
            title = person.get("current_job_title") or ""
            if not _is_decision_maker(title):
                continue
            pid = person.get("person_id")
            if pid:
                candidates.append((pid, person, company))

        pagination = resp.get("pagination") or {}
        if page >= (pagination.get("total_page") or 1):
            break

    logger.info("[Stage 2] %d decision-maker candidate(s) found at %s",
                len(candidates), company.domain)
    return candidates


# ── Phase B: bulk enrich (ONE call for all companies combined) ────────────────

def enrich_contacts(candidates: List[Candidate]) -> List[Contact]:
    """
    Enrich all candidates in a single bulk-enrich call.
    Call this ONCE after collecting candidates from all companies.
    Bulk-enrich accepts up to 50 person_ids per call.
    """
    if not candidates:
        return []

    client = _client()
    contacts: List[Contact] = []
    seen_emails: set = set()

    # Process in batches of 50 (API limit)
    for batch_start in range(0, len(candidates), 50):
        batch = candidates[batch_start:batch_start + 50]

        payload_data = [
            {"identifier": pid, "person_id": pid}
            for pid, _, _ in batch
        ]

        resp = client.post("/bulk-enrich-person", json={
            "data": payload_data,
            "only_verified_email": True,
        })

        enriched: Dict[str, dict] = {}
        for match in (resp.get("matched") or []):
            pid = match.get("identifier")
            person = match.get("person") or {}
            if pid:
                enriched[pid] = person

        for pid, base_person, company in batch:
            enriched_person = enriched.get(pid, {})

            email_obj = enriched_person.get("email") or {}
            email_addr = email_obj.get("email", "").strip().lower()
            status = email_obj.get("status", "")
            revealed = email_obj.get("revealed", False)

            if not email_addr or status != "VERIFIED" or not revealed:
                continue
            if email_addr in seen_emails:
                continue
            seen_emails.add(email_addr)

            person = {**base_person, **enriched_person}
            first = person.get("first_name") or ""
            last = person.get("last_name") or ""
            full = person.get("full_name") or f"{first} {last}".strip()
            title = person.get("current_job_title") or ""
            linkedin = person.get("linkedin_url") or ""

            contacts.append(Contact(
                first_name=first,
                last_name=last,
                full_name=full,
                title=title,
                company_domain=company.domain,
                company_name=company.name,
                linkedin_url=linkedin or None,
                email=email_addr,
                email_status=status,
            ))

    logger.info("[Stage 2] %d verified contact(s) after enrichment", len(contacts))
    return contacts
