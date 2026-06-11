from dataclasses import dataclass
from typing import Optional


@dataclass
class Company:
    domain: str
    name: Optional[str] = None
    industry: Optional[str] = None
    employee_count: Optional[int] = None
    location: Optional[str] = None


@dataclass
class Contact:
    first_name: str
    last_name: str
    full_name: str
    title: str
    company_domain: str
    company_name: Optional[str] = None
    linkedin_url: Optional[str] = None
    email: Optional[str] = None
    email_status: Optional[str] = None   # "valid", "unverified", etc.
    email_confidence: Optional[int] = None
