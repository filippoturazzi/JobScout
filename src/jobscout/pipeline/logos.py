"""The company's logo, read from the board's own payload (``Job.raw``).

Every default board but the GitHub repos sends one: Himalayas as ``companyLogo``, Remotive as
``company_logo`` (and ``company_logo_url``), LinkedIn and Indeed through JobSpy as
``company_logo``. Reading it from ``raw`` instead of a column means jobs fetched before this
existed get their logo too.

Without one, the company's own site gives its icon, but only when the posting names that site: a
domain guessed from the company's name would sometimes show another company's logo.
"""

import re
from urllib.parse import urlsplit

from jobscout.models import Job
from jobscout.sources.text import fold

LOGO_KEYS = ("companyLogo", "company_logo", "company_logo_url")

# Google's icon service, asked by domain. For a site with no icon it answers a 16 px globe, which
# the page recognises by its size and hides (`companyLogo` in web/js/jobcard.js).
ICON_URL = "https://www.google.com/s2/favicons?domain={domain}&sz=128"

_HOST_RE = re.compile(r"(?:https?://|@)((?:[a-z0-9-]+\.)+[a-z]{2,})", re.IGNORECASE)
# "acme.com.br": the name is the third label from the end, not the second.
_SECOND_LEVEL = frozenset({"com", "org", "net", "gov", "edu", "co"})
_MIN_NAME = 3


def company_logo_of(job: Job) -> str | None:
    """The first https logo URL in the job's payload, or None (the page shows the initial)."""
    for key in LOGO_KEYS:
        value = job.raw.get(key)
        if isinstance(value, str) and _is_https_url(value.strip()):
            return value.strip()
    domain = _site_named_by(job)
    return ICON_URL.format(domain=domain) if domain else None


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(text))


def _site_named_by(job: Job) -> str | None:
    """The first domain in the posting whose name is the company's ("Mimix AI": mimix-ai.xyz)."""
    company = _squash(job.company)
    if len(company) < _MIN_NAME:
        return None
    texts = [job.description, *(v for v in job.raw.values() if isinstance(v, str))]
    for text in texts:
        for host in _HOST_RE.findall(text):
            labels = host.lower().split(".")
            country = len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL
            site = labels[-3:] if country else labels[-2:]
            if _squash(site[0]) == company:
                return ".".join(site)
    return None


def _is_https_url(value: str) -> bool:
    # https only: the page loads it as an <img>, so no other scheme and no mixed content.
    parts = urlsplit(value)
    return parts.scheme == "https" and bool(parts.netloc)
