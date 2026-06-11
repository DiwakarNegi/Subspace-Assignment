"""
Stage 3: Brevo — send personalized transactional email to each contact.

API docs  : https://developers.brevo.com/reference/sendtransacemail
Auth      : api-key: {api_key}  (header)
Endpoint  : POST https://api.brevo.com/v3/smtp/email

IMPORTANT before running live:
  • Verify your SENDER_EMAIL domain in Brevo (Settings → Senders & IP)
  • Ensure your Brevo account is not in trial / sandbox mode
"""
import logging

from outreach.http import APIError, HTTPClient, RateLimiter
from outreach.models import Contact
import outreach.config as cfg
import outreach.email_templates as templates

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.brevo.com/v3"


def _client() -> HTTPClient:
    return HTTPClient(
        base_url=_BASE_URL,
        headers={
            "api-key": cfg.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        rate_limiter=RateLimiter(cfg.BREVO_RATE_LIMIT),
    )


def send_email(contact: Contact) -> bool:
    """Send one personalized email. Returns True on success, False on skip/failure."""
    if not contact.email:
        logger.warning("[Stage 3] Skipping %s — no email address.", contact.full_name)
        return False

    company_name = contact.company_name or contact.company_domain
    first_name   = contact.first_name or (contact.full_name.split()[0] if contact.full_name else "there")

    copy = templates.render(
        first_name=first_name,
        company_name=company_name,
        title=contact.title,
        sender_name=cfg.SENDER_NAME or cfg.SENDER_EMAIL,
        sender_email=cfg.SENDER_EMAIL,
    )

    payload = {
        "sender": {"name": cfg.SENDER_NAME or cfg.SENDER_EMAIL, "email": cfg.SENDER_EMAIL},
        "to": [{"email": contact.email, "name": contact.full_name or contact.email}],
        "subject": copy["subject"],
        "htmlContent": copy["html"],
        "textContent": copy["text"],
    }

    client = _client()
    resp = client.post("/smtp/email", json=payload)
    message_id = resp.get("messageId", "")
    logger.info(
        "[Stage 3] Sent → %s <%s>  messageId=%s",
        contact.full_name,
        contact.email,
        message_id,
    )
    return True
