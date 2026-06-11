import os
import sys
from dotenv import load_dotenv

load_dotenv()

# ── Stage 1 provider: "ocean" (default) or "apollo" ──────────────────────────
# Set STAGE1_PROVIDER=apollo if Ocean.io won't accept your email address.
STAGE1_PROVIDER = os.getenv("STAGE1_PROVIDER", "ocean").lower()

# ── API keys ──────────────────────────────────────────────────────────────────
OCEAN_API_KEY    = os.getenv("OCEAN_API_KEY", "")
APOLLO_API_KEY   = os.getenv("APOLLO_API_KEY", "")   # used when STAGE1_PROVIDER=apollo
PROSPEO_API_KEY  = os.getenv("PROSPEO_API_KEY", "")
BREVO_API_KEY    = os.getenv("BREVO_API_KEY", "")

# ── Sender ────────────────────────────────────────────────────────────────────
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
SENDER_NAME  = os.getenv("SENDER_NAME", "")

# ── Stage tuning ──────────────────────────────────────────────────────────────
OCEAN_MAX_COMPANIES          = int(os.getenv("OCEAN_MAX_COMPANIES", "10"))
PROSPEO_MAX_CONTACTS         = int(os.getenv("PROSPEO_MAX_CONTACTS", "5"))
PROSPEO_MIN_EMAIL_CONFIDENCE = int(os.getenv("PROSPEO_MIN_CONFIDENCE", "70"))

# ── Rate limits (requests / second) ──────────────────────────────────────────
OCEAN_RATE_LIMIT   = float(os.getenv("OCEAN_RATE_LIMIT", "0.5"))
PROSPEO_RATE_LIMIT = float(os.getenv("PROSPEO_RATE_LIMIT", "1.0"))
BREVO_RATE_LIMIT   = float(os.getenv("BREVO_RATE_LIMIT", "2.0"))

# ── Title keywords that qualify someone as a decision-maker ───────────────────
DECISION_MAKER_TITLES = [
    "ceo", "cto", "cfo", "coo", "cmo", "cpo", "cro", "ciso",
    "founder", "co-founder", "cofounder", "president",
    "vp", "vice president", "vice-president",
    "director", "head of", "chief",
]

# ── Debug output directory ────────────────────────────────────────────────────
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "out")


def validate(dry_run: bool = False) -> None:
    """Abort early if required env vars are missing."""
    missing = []

    # Stage 1 key check depends on which provider is selected
    if STAGE1_PROVIDER == "apollo":
        if not APOLLO_API_KEY:
            missing.append("APOLLO_API_KEY  (required when STAGE1_PROVIDER=apollo)")
    else:
        if not OCEAN_API_KEY:
            missing.append("OCEAN_API_KEY  (required when STAGE1_PROVIDER=ocean)")

    if not PROSPEO_API_KEY:
        missing.append("PROSPEO_API_KEY")

    if not dry_run:
        if not BREVO_API_KEY:
            missing.append("BREVO_API_KEY")
        if not SENDER_EMAIL:
            missing.append("SENDER_EMAIL")

    if missing:
        print("[config] Missing required env vars:")
        for m in missing:
            print(f"         {m}")
        print("[config] Copy .env.example to .env and fill in the values.")
        sys.exit(1)
