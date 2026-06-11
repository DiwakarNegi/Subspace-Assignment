"""
Orchestrator: Stage 1 → Stage 2 → safety checkpoint → Stage 3.

Partial failures (one bad company, one bad contact) are collected and reported
at the end rather than crashing the entire run.
"""
import json
import logging
import os
import sys
import time
from typing import List, Tuple

from outreach.models import Company, Contact
from outreach.stages import prospeo, brevo
import outreach.config as cfg

# Stage 1 provider is selected at runtime via STAGE1_PROVIDER env var.
# Set STAGE1_PROVIDER=apollo in .env if Ocean.io won't accept your email.
if cfg.STAGE1_PROVIDER == "apollo":
    from outreach.stages import apollo as _stage1
else:
    from outreach.stages import ocean as _stage1
import outreach.email_templates as templates

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _dump(filename: str, data: object) -> None:
    os.makedirs(cfg.OUTPUT_DIR, exist_ok=True)
    path = os.path.join(cfg.OUTPUT_DIR, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
    logger.debug("Saved %s", path)


def _contact_row(c: Contact) -> dict:
    return {
        "name": c.full_name,
        "title": c.title,
        "company": c.company_name or c.company_domain,
        "email": c.email,
        "linkedin": c.linkedin_url,
        "email_status": c.email_status,
    }


# ── Safety checkpoint ─────────────────────────────────────────────────────────

def _safety_checkpoint(contacts: List[Contact], seed_domain: str) -> bool:
    print("\n" + "=" * 62)
    print("  OUTREACH SUMMARY — REVIEW BEFORE SENDING")
    print("=" * 62)
    print(f"  Seed domain  : {seed_domain}")
    print(f"  Contacts     : {len(contacts)}")
    print()

    if not contacts:
        print("  No contacts with verified emails. Nothing to send.")
        return False

    print("  Contact list:")
    for i, c in enumerate(contacts, 1):
        name_col  = (c.full_name or c.email)[:30]
        title_col = c.title[:32]
        print(f"    {i:2}. {name_col:<30}  {title_col:<32}  {c.email}")

    print()
    print("  Sample email (first contact):")
    print("-" * 62)
    c = contacts[0]
    copy = templates.render(
        first_name=c.first_name or (c.full_name.split()[0] if c.full_name else "there"),
        company_name=c.company_name or c.company_domain,
        title=c.title,
        sender_name=cfg.SENDER_NAME or cfg.SENDER_EMAIL,
        sender_email=cfg.SENDER_EMAIL,
    )
    print(copy["text"])
    print("-" * 62)

    while True:
        answer = input("\n  Send these emails? [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            print("  Aborted. No emails sent.")
            return False
        print("  Please enter y or n.")


# ── Error report ──────────────────────────────────────────────────────────────

def _error_report(errors: List[Tuple[str, str]]) -> None:
    if not errors:
        return
    print(f"\n--- Error report ({len(errors)} item(s)) ---")
    for entity, msg in errors:
        print(f"  {entity}: {msg}")


# ── Main pipeline ─────────────────────────────────────────────────────────────

def run(seed_domain: str, dry_run: bool = False, manual_companies: list = None) -> None:
    cfg.validate(dry_run=dry_run)

    errors: List[Tuple[str, str]] = []

    # ── Stage 1: lookalike companies ──────────────────────────────────────────
    if manual_companies:
        print(f"\n[Stage 1] Skipped — using {len(manual_companies)} manually provided domain(s).")
        companies: List[Company] = [Company(domain=d) for d in manual_companies]
    else:
        provider_label = "Apollo.io" if cfg.STAGE1_PROVIDER == "apollo" else "Ocean.io"
        print(f"\n[Stage 1] Finding lookalike companies via {provider_label} for: {seed_domain}")
        try:
            companies = _stage1.find_lookalikes(seed_domain)
        except Exception as exc:
            print(f"[Stage 1] FATAL -- {exc}")
            sys.exit(1)

        if not companies:
            print(f"[Stage 1] No lookalike companies returned. Check your {provider_label} API key and quota.")
            sys.exit(0)

    print(f"[Stage 1] {len(companies)} lookalike companies found.")
    _dump("stage1_companies.json", [{"domain": c.domain, "name": c.name} for c in companies])

    # ── Stage 2: Prospeo — Phase A: search all companies ─────────────────────
    print(f"\n[Stage 2] Searching for decision-makers via Prospeo...")
    all_candidates = []

    for company in companies:
        label = f"{company.name or company.domain} ({company.domain})"
        print(f"  > {label}", end="", flush=True)
        try:
            candidates = prospeo.search_candidates(company)
            all_candidates.extend(candidates)
            print(f"  — {len(candidates)} candidate(s)")
        except Exception as exc:
            print(f"  — ERROR: {exc}")
            errors.append((company.domain, str(exc)))

    print(f"[Stage 2] {len(all_candidates)} total candidates. Waiting 15s before enrichment to respect rate limits...")
    time.sleep(15)
    print("[Stage 2] Enriching for emails (1 API call)...")

    # Phase B: ONE bulk-enrich call for all candidates combined
    all_contacts: List[Contact] = []
    try:
        all_contacts = prospeo.enrich_contacts(all_candidates)
    except Exception as exc:
        print(f"[Stage 2] Enrich ERROR: {exc}")
        errors.append(("bulk-enrich", str(exc)))

    print(f"[Stage 2] Total: {len(all_contacts)} contact(s) with verified emails.")
    _dump("stage2_contacts.json", [_contact_row(c) for c in all_contacts])

    if not all_contacts:
        print("\nNo contacts with verified emails found. Nothing to send.")
        _error_report(errors)
        return

    # ── Dry run exits here ────────────────────────────────────────────────────
    if dry_run:
        print("\n[--dry-run] Would send to:")
        for c in all_contacts:
            print(f"  {(c.full_name or ''):<30}  {c.email}  ({c.company_domain})")
        _error_report(errors)
        return

    # ── Safety checkpoint ─────────────────────────────────────────────────────
    if not _safety_checkpoint(all_contacts, seed_domain):
        _error_report(errors)
        return

    # ── Stage 3: Brevo ────────────────────────────────────────────────────────
    print(f"\n[Stage 3] Sending emails via Brevo...")
    sent = failed = 0

    for contact in all_contacts:
        try:
            ok = brevo.send_email(contact)
            if ok:
                sent += 1
                print(f"  OK  {(contact.full_name or ''):<30}  {contact.email}")
            else:
                failed += 1
        except Exception as exc:
            failed += 1
            errors.append((contact.email or contact.full_name, str(exc)))
            print(f"  FAIL  {(contact.full_name or ''):<30}  {contact.email}  -- {exc}")

    print(f"\n[Stage 3] Done — sent: {sent}  failed: {failed}")
    _error_report(errors)
