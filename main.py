#!/usr/bin/env python3
"""
Cold-outreach pipeline entry point.

Usage:
    python main.py acme.com                          # full run
    python main.py acme.com --dry-run                # stages 1-2, no emails
    python main.py acme.com --companies x.com,y.com  # skip Stage 1, use these domains
"""
import argparse
import logging
import sys

from outreach.pipeline import run


def _strip_protocol(domain: str) -> str:
    domain = domain.strip().lower()
    for prefix in ("https://", "http://", "www."):
        if domain.startswith(prefix):
            domain = domain[len(prefix):]
    return domain.rstrip("/")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated cold-outreach pipeline: domain > lookalikes > contacts > emails",
    )
    parser.add_argument(
        "domain",
        help="Seed company domain, e.g. acme.com",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run stages 1-2 only; print what would be sent, do not call Brevo.",
    )
    parser.add_argument(
        "--companies",
        help="Skip Stage 1: comma-separated list of domains to use directly, e.g. x.com,y.com",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO)",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s  %(levelname)-8s  %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    domain = _strip_protocol(args.domain)
    if not domain:
        print("Error: domain cannot be empty.")
        sys.exit(1)

    manual_companies = None
    if args.companies:
        manual_companies = [_strip_protocol(d) for d in args.companies.split(",") if d.strip()]

    run(domain, dry_run=args.dry_run, manual_companies=manual_companies)


if __name__ == "__main__":
    main()
