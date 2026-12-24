"""Community job repos on GitHub, where each open issue is one posting. No key needed.

``GET https://api.github.com/repos/{owner}/{repo}/issues`` is a documented endpoint. Without a
token GitHub allows 60 requests an hour per IP, and a run needs about one per repo.

The configured repos are assumed to be Brazilian communities (`backend-br/vagas` and
`frontendbr/vagas` by default): a location that names no country is taken to be in Brazil.
"""

import logging
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import httpx

from jobscout import __version__
from jobscout.sources.base import RawJob, SearchQuery
from jobscout.sources.regions import countries_in
from jobscout.sources.text import fold, markdown_to_text

API_URL = "https://api.github.com"
USER_AGENT = f"jobscout/{__version__} (+https://github.com/filippoturazzi/jobscout)"

log = logging.getLogger(__name__)

# Labels about the issue, not the job (folded).
_HOUSEKEEPING = frozenset(
    {"verificada", "formato-sugerido", "link-quebrado", "stale", "avisos", "⚠️ avisos"}
)
_STAFF = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})

_BRACKET_RE = re.compile(r"^\s*\[([^\]]*)\]\s*(?:[-–—:]\s*)?")
# All of these read folded text.
_REMOTE_RE = re.compile(r"\bremot[oae]\b|\bhome ?office\b|\banywhere\b")
_ON_PREMISES_RE = re.compile(
    r"\bhibrid[oa]\b|\bhybrid\b|\bpresencial\b|\bon-?site\b|\balocad[oa]\b"
)
_REMOTE_LABELS = frozenset({"remoto", "remote"})
_ON_PREMISES_LABELS = {
    "hibrido": "Híbrido",
    "hybrid": "Híbrido",
    "presencial": "Presencial",
    "alocado": "Presencial",
}

_COMPANY_AFTER_RE = re.compile(r"\s(?:na|no|at|@)\s+([^()\[\]]+)$", re.IGNORECASE)
_COMPANY_DASH_RE = re.compile(r"\s[-–—]\s+([^()\[\]]+)$")
_COMPANY_PARENS_RE = re.compile(r"\(([^()]+)\)+\s*$")
_TRAILING_SYMBOLS_RE = re.compile(r"[^\w.!+]+$")  # an emoji after the name
_MAX_COMPANY_WORDS = 4
_NOT_A_COMPANY_RE = re.compile(
    r"\b(?:remot[oae]|hibrid[oa]|hybrid|presencial|home ?office|usd|brl|eur|clt|pj"
    r"|nuvem|cloud|area|junior|pleno|senior|jr|sr|estagio|brasil|brazil|latam)\b"
)


class GitHubSource:
    name = "github"
    supports_search = False
    term_budget: int | None = None
    all_remote = False
    searches_by_location = False

    def __init__(
        self,
        repos: Sequence[str],
        token: str | None = None,
        client: httpx.Client | None = None,
        max_pages: int = 5,
    ) -> None:
        self._repos = list(repos)
        self._token = token
        self._client = client
        self._max_pages = max_pages

    def fetch(self, query: SearchQuery) -> list[RawJob]:
        if self._client is not None:
            return self._fetch_with(self._client)
        headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        # A renamed repo answers with a redirect to its new address.
        with httpx.Client(timeout=30.0, headers=headers, follow_redirects=True) as client:
            return self._fetch_with(client)

    def _fetch_with(self, client: httpx.Client) -> list[RawJob]:
        return [job for repo in self._repos for job in self._fetch_repo(client, repo)]

    def _fetch_repo(self, client: httpx.Client, repo: str) -> list[RawJob]:
        jobs: dict[str, RawJob] = {}
        for page in range(1, self._max_pages + 1):
            response = client.get(
                f"{API_URL}/repos/{repo}/issues",
                params={"state": "open", "per_page": 100, "page": page},
            )
            _raise_for_rate_limit(response)
            response.raise_for_status()
            for item in response.json():
                if not isinstance(item, dict):
                    log.warning("github: skipping malformed item %r: not a dict", item)
                    continue
                try:
                    if _is_posting(item):
                        job = _to_raw(repo, item)
                        # An issue opened between two requests shifts the pages by one.
                        jobs.setdefault(job.external_id, job)
                except (KeyError, TypeError, ValueError) as exc:
                    log.warning("github: skipping malformed item in %s: %r", repo, exc)
            if "next" not in response.links:
                break
        return list(jobs.values())


def _raise_for_rate_limit(response: httpx.Response) -> None:
    limited = response.status_code == 429 or (
        response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0"
    )
    if limited:
        raise RuntimeError(
            "GitHub's hourly rate limit was reached; try again later or set GITHUB_TOKEN"
        )


def _job_labels(item: dict[str, Any]) -> list[str]:
    names = [str(label["name"]) for label in item.get("labels") or []]
    return [name for name in names if fold(name) not in _HOUSEKEEPING]


def _is_posting(item: dict[str, Any]) -> bool:
    """False for pull requests and for the maintainers' own notices (the repo's rules)."""
    if "pull_request" in item:
        return False
    return bool(_job_labels(item)) or item.get("author_association") not in _STAFF


def _company_of(title: str, labels: list[str]) -> str:
    """The company a title names, or "" when unsure: a wrong name is worse than none."""
    known = {fold(label) for label in labels}
    for pattern in (_COMPANY_AFTER_RE, _COMPANY_DASH_RE):
        if match := pattern.search(title):
            # The regex takes the leftmost separator; the company follows the last one.
            company = _TRAILING_SYMBOLS_RE.sub("", match[1])
            while deeper := pattern.search(company):
                company = deeper[1]
            if _is_company(company, known):
                return company.strip()
    # Parentheses hold the stack as often as the company, so only a lone word counts.
    match = _COMPANY_PARENS_RE.search(title)
    if match and match[1].strip().isalpha() and _is_company(match[1], known):
        return match[1].strip()
    return ""


def _is_company(text: str, labels: set[str]) -> bool:
    folded = fold(text)
    return (
        0 < len(folded.split()) <= _MAX_COMPANY_WORDS
        # "na hsnlabs" names a company, "no time de dados" does not.
        and (" " not in folded or not text.strip()[0].islower())
        and folded not in labels
        and not _NOT_A_COMPANY_RE.search(folded)
    )


def _place_and_mode(bracket: str | None, labels: list[str]) -> tuple[str | None, bool]:
    """The location text and whether the job is remote; the bracket outranks the labels."""
    place = (bracket or "").strip()
    folded = fold(place)
    says_remote = bool(_REMOTE_RE.search(folded))
    on_premises = bool(_ON_PREMISES_RE.search(folded))
    names = [fold(label) for label in labels]
    if says_remote and not on_premises:
        return place, True
    if on_premises and not says_remote:
        return place, False
    if _REMOTE_LABELS.intersection(names):
        return place or None, True
    if not on_premises:
        # Filters read the work mode from the words of the location, not from the tags.
        mode = next((_ON_PREMISES_LABELS[n] for n in names if n in _ON_PREMISES_LABELS), None)
        place = ", ".join(part for part in (place, mode) if part)
    return place or None, False


def _to_raw(repo: str, item: dict[str, Any]) -> RawJob:
    full_title = str(item["title"])
    match = _BRACKET_RE.match(full_title)
    title = (full_title[match.end() :] if match else full_title).strip()
    if not title:
        raise ValueError("empty title")
    labels = _job_labels(item)
    location, remote = _place_and_mode(match[1] if match else None, labels)
    raw = dict(item)
    if not countries_in(location or ""):
        # What the scraped sources record too: the country a bare "Joinville/SC" is in.
        raw["searched_region"] = "Brazil"
    created = datetime.fromisoformat(item["created_at"])
    return RawJob(
        source="github",
        external_id=f"{repo}#{item['number']}",
        title=title,
        company=_company_of(title, labels),
        location=location,
        remote=remote,
        url=item["html_url"],
        description=markdown_to_text(item.get("body") or "") or title,
        tags=labels,
        posted_at=created.astimezone(UTC).replace(tzinfo=None),
        raw=raw,
    )
