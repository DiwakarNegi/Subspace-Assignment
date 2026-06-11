# Automated Cold-Outreach Pipeline

One seed domain in → lookalike companies → decision-maker contacts + verified emails → personalized emails out.

## Pipeline

| Stage | Tool | Input → Output |
|-------|------|----------------|
| 1 | Ocean.io / Apollo.io | Seed domain → lookalike company domains |
| 2 | Prospeo | Domain → decision-makers + verified emails (two-step: search + bulk-enrich) |
| — | Safety checkpoint | Print full contact list + sample email copy, require `y` before sending |
| 3 | Brevo | Send personalized transactional emails |

> **Note**: Prospeo returns verified emails directly via its bulk-enrich endpoint, eliminating any need for a separate email-verification service.

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure API keys
copy .env.example .env
# Edit .env — fill in all keys + SENDER_EMAIL

# 3. Verify your sender email in Brevo
#    Brevo -> Settings -> Senders & IP -> Add a sender
```

## Running

```bash
# Dry run — stages 1 + 2, prints what would be sent, no emails fired
python main.py acme.com --dry-run

# Skip Stage 1 — supply target domains directly (useful when Stage 1 API quota is exhausted)
python main.py acme.com --dry-run --companies stripe.com,notion.so,figma.com

# Full run — all three stages, asks for y/n before sending
python main.py acme.com

# Debug HTTP traffic
python main.py acme.com --dry-run --log-level DEBUG
```

## Flags

| Flag | Effect |
|------|--------|
| `--dry-run` | Stages 1 + 2 only; prints contact list; **does not call Brevo** |
| `--companies x,y` | Skips Stage 1 entirely; uses supplied domains as lookalikes |
| `--log-level DEBUG` | Logs every HTTP request URL for debugging API calls |

## Stage 1 providers

Set `STAGE1_PROVIDER` in `.env`:

| Value | Service | Notes |
|-------|---------|-------|
| `ocean` | Ocean.io | Requires a company email to sign up |
| `apollo` | Apollo.io | Free plan; use `--companies` if search endpoints are rate-limited |

## Intermediate results

Each stage dumps JSON to `out/` for inspection without re-running:

- `out/stage1_companies.json` — lookalike domains
- `out/stage2_contacts.json` — verified contacts

## Resilience

- **Retries + backoff**: up to 5 retries with exponential backoff (4 s → 8 s → 16 s → 32 s → 64 s) on 429 / 5xx; `Retry-After` header respected
- **Rate limiting**: per-API token-bucket limiter; Prospeo search and enrich phases are separated by a 15 s pause to respect the rate-limit window
- **Partial failures**: one failed company or contact is logged and skipped; the rest continue uninterrupted
- **Deduplication**: email addresses deduplicated globally before Stage 3 — the same address is never mailed twice
- **Validation**: only Prospeo-verified + revealed emails are accepted

## Email copy

Edit `outreach/email_templates.py` — `SUBJECT`, `HTML`, and `TEXT` are top-level constants. No logic to touch.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `STAGE1_PROVIDER` | No | `ocean` or `apollo` (default: `apollo`) |
| `OCEAN_API_KEY` | If Stage 1 = ocean | Ocean.io API key |
| `APOLLO_API_KEY` | If Stage 1 = apollo | Apollo.io API key |
| `PROSPEO_API_KEY` | Yes | Prospeo API key (Stage 2) |
| `BREVO_API_KEY` | Yes (non-dry-run) | Brevo API key (Stage 3) |
| `SENDER_EMAIL` | Yes (non-dry-run) | Verified sender address in Brevo |
| `SENDER_NAME` | No | Display name for outgoing emails |
| `OCEAN_MAX_COMPANIES` | No | Max lookalike companies (default: 10) |
| `PROSPEO_MAX_CONTACTS` | No | Max contacts per company (default: 5) |
