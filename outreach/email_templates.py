"""
Outreach email copy — keep this file separate from logic so it's easy to tweak live.
Edit the templates here without touching pipeline or stage code.
"""
from typing import Optional


SUBJECT = "Quick question, {first_name}"

HTML = """\
<html>
<body style="font-family:Georgia,serif;font-size:15px;color:#222;max-width:560px;line-height:1.6">
  <p>Hi {first_name},</p>

  <p>
    I've been following {company_name} for a while — {company_blurb}
    That kind of traction is hard to miss.
  </p>

  <p>
    I work with {role_context} at companies going through exactly that growth stage.
    We help them <strong>cut the manual overhead of [specific workflow] by 40-60%</strong>
    in the first 60 days — without adding headcount.
    Teams like [Company A] and [Company B] went from [problem] to [outcome] within a quarter.
  </p>

  <p>
    Would a 15-minute call make sense to see if there's a fit?
    I'll keep it tight and come prepared — no pitch deck, just a direct conversation.
  </p>

  <p>
    Best,<br>
    {sender_name}<br>
    <a href="mailto:{sender_email}">{sender_email}</a>
  </p>
</body>
</html>"""

TEXT = """\
Hi {first_name},

I've been following {company_name} for a while — {company_blurb} That kind of traction is hard to miss.

I work with {role_context} at companies going through exactly that growth stage. We help them cut the manual overhead of [specific workflow] by 40-60% in the first 60 days — without adding headcount. Teams like [Company A] and [Company B] went from [problem] to [outcome] within a quarter.

Would a 15-minute call make sense to see if there's a fit? I'll keep it tight and come prepared — no pitch deck, just a direct conversation.

Best,
{sender_name}
{sender_email}
"""


def _role_context(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ("cto", "engineer", "technical", "tech", "infra", "platform")):
        return "engineering leaders"
    if any(k in t for k in ("cmo", "marketing", "growth", "brand", "demand")):
        return "marketing and growth teams"
    if any(k in t for k in ("cro", "sales", "revenue", "account", "business development")):
        return "sales and revenue teams"
    if any(k in t for k in ("coo", "operations", "ops", "supply", "logistics")):
        return "operations leaders"
    if any(k in t for k in ("cfo", "finance", "financial", "accounting")):
        return "finance teams"
    if any(k in t for k in ("cpo", "product", "design", "ux")):
        return "product teams"
    return "leadership teams"


def _company_blurb(company_name: str, industry: Optional[str]) -> str:
    if industry:
        return f"what you're doing in {industry} stands out."
    return f"the progress {company_name} is making is genuinely impressive."


def render(
    first_name: str,
    company_name: str,
    title: str,
    sender_name: str,
    sender_email: str,
    industry: Optional[str] = None,
) -> dict:
    """Return dict with keys: subject, html, text."""
    ctx = {
        "first_name": first_name or "there",
        "company_name": company_name,
        "role_context": _role_context(title),
        "company_blurb": _company_blurb(company_name, industry),
        "sender_name": sender_name,
        "sender_email": sender_email,
    }
    return {
        "subject": SUBJECT.format(**ctx),
        "html": HTML.format(**ctx),
        "text": TEXT.format(**ctx),
    }
