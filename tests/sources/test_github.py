import httpx
import pytest
import respx

from jobscout.models import Job, UserPreferences
from jobscout.pipeline.filters import job_matches_preferences, work_mode_of
from jobscout.sources.base import SearchQuery
from jobscout.sources.github import API_URL, GitHubSource
from tests.conftest import load_fixture

REPO = "backend-br/vagas"
ISSUES_URL = f"{API_URL}/repos/{REPO}/issues"


@pytest.fixture
def sample():
    return load_fixture("github_issues.json")


def _issue(title="[Remoto] Dev - Acme", labels=(), **kw):
    return {
        "number": 1,
        "title": title,
        "html_url": f"https://github.com/{REPO}/issues/1",
        "created_at": "2026-12-01T10:00:00Z",
        "author_association": "NONE",
        "labels": [{"name": name} for name in labels],
        "body": "A job.",
    } | kw


def _fetch(items):
    respx.get(ISSUES_URL).mock(return_value=httpx.Response(200, json=items))
    return GitHubSource(repos=[REPO]).fetch(SearchQuery())


def _as_job(raw):
    return Job(content_hash="h", **raw.model_dump())


@respx.mock
def test_fetch_maps_fields(sample):
    job = {j.external_id: j for j in _fetch(sample)}[f"{REPO}#12509"]
    assert job.source == "github"
    assert job.title == "Forward Deployed Engineer · Python & AI Agents na hsnlabs"
    assert job.company == "hsnlabs"
    assert job.location == "São Paulo - Híbrido"
    assert job.remote is False
    assert job.url == "https://github.com/backend-br/vagas/issues/12509"
    assert job.posted_at is not None and job.posted_at.tzinfo is None
    assert "Python" in job.tags and "verificada" not in job.tags
    assert job.raw["title"].startswith("[São Paulo - Híbrido]")
    assert "##" not in job.description


@respx.mock
def test_rules_issues_and_pull_requests_are_not_postings(sample):
    items = [*sample, _issue(number=2, pull_request={"url": "x"})]
    numbers = {j.external_id.split("#")[1] for j in _fetch(items)}
    # 11027 has no label; 7263 carries only the notices label.
    assert numbers.isdisjoint({"2", "11027", "7263"})
    assert len(numbers) == 8


@respx.mock
def test_a_maintainers_labelled_posting_and_an_outsiders_unlabelled_one_are_kept():
    items = [
        _issue(number=1, author_association="MEMBER", labels=["Pleno"]),
        _issue(number=2, author_association="NONE"),
    ]
    assert len(_fetch(items)) == 2


@pytest.mark.parametrize(
    ("title", "labels", "company"),
    [
        ("[Remoto] Dev java junior - DB1", [], "DB1"),
        ("[Remoto] Full-stack Engineer • Node.js (Strider)", ["Node.js"], "Strider"),
        ("[SP] Dev (Python / IA) na Ártemis", [], "Ártemis"),
        ("[Joinville/SC] Full Stack Developer (Node.js + React)", ["Node.js"], ""),
        ("[Remoto] Back-end Engineer. Net (USD)", [], ""),
        ("[Remoto] Backend developer (Python)", ["Python"], ""),
        ("[SP] Especialista no time de dados", [], ""),
        ("[SP] Dev na Evertec 🧡", [], "Evertec"),
        ("Dev Java - Remoto", [], ""),
        ("[Remoto] Dev Java", [], ""),
    ],
)
@respx.mock
def test_company_is_read_from_the_title_or_left_empty(title, labels, company):
    assert _fetch([_issue(title, labels)])[0].company == company


@pytest.mark.parametrize(
    ("title", "labels", "mode"),
    [
        ("[Remoto] Dev", [], "remote"),
        ("[Home Office] Dev", [], "remote"),
        ("[São Paulo ou Remoto, Brasil] Dev", [], "remote"),
        ("[São Paulo, Brazil] Dev", ["Remoto"], "remote"),
        ("[Remoto] Dev", ["Remoto", "Híbrido"], "remote"),
        ("[Híbrido em SP] Dev", ["Remoto", "Híbrido"], "hybrid"),
        ("[Joinville/SC] Dev", ["Híbrido"], "hybrid"),
        ("[Nova Lima, Brasil] Dev", ["Alocado"], "onsite"),
        ("[Valinhos/SP] Dev", ["Presencial"], "onsite"),
        ("[Valinhos/SP] Dev", [], None),
    ],
)
@respx.mock
def test_work_mode_survives_from_the_bracket_or_the_labels(title, labels, mode):
    assert work_mode_of(_as_job(_fetch([_issue(title, labels)])[0])) == mode


@respx.mock
def test_a_brazilian_city_passes_for_brazil_and_a_foreign_one_does_not():
    prefs = UserPreferences(user_id=1, regions=["Brasil"])
    here, abroad = _fetch(
        [
            _issue("[Joinville/SC] Dev", number=1),
            _issue("[Cidade do México, México] Dev", number=2),
        ]
    )
    assert here.raw["searched_region"] == "Brazil"
    assert "searched_region" not in abroad.raw
    assert job_matches_preferences(_as_job(here), prefs)
    assert not job_matches_preferences(_as_job(abroad), prefs)


@respx.mock
def test_missing_bracket_and_body():
    job = _fetch([_issue("CTO na Belluarah", body=None)])[0]
    assert (job.location, job.company, job.description) == (None, "Belluarah", job.title)


@respx.mock
def test_malformed_items_are_skipped():
    broken = _issue(number=3)
    del broken["html_url"]
    assert len(_fetch(["nope", broken, _issue("[Remoto]", number=4), _issue()])) == 1


@respx.mock
def test_every_repo_is_read_and_pages_are_followed_up_to_the_cap():
    page = {"n": 0}

    def answer(request):
        page["n"] += 1
        link = f'<{ISSUES_URL}?page={page["n"] + 1}>; rel="next"'
        return httpx.Response(200, json=[_issue(number=page["n"])], headers={"Link": link})

    first = respx.get(ISSUES_URL).mock(side_effect=answer)
    other = respx.get(f"{API_URL}/repos/a/b/issues").mock(
        return_value=httpx.Response(200, json=[_issue()])
    )
    jobs = GitHubSource(repos=[REPO, "a/b"], max_pages=3).fetch(SearchQuery())
    assert (first.call_count, other.call_count) == (3, 1)
    assert len({j.external_id for j in jobs}) == 4


@pytest.mark.parametrize("status", [403, 429])
@respx.mock
def test_rate_limit_raises_a_readable_error(status):
    respx.get(ISSUES_URL).mock(
        return_value=httpx.Response(status, headers={"x-ratelimit-remaining": "0"})
    )
    with pytest.raises(RuntimeError, match="rate limit.*GITHUB_TOKEN"):
        GitHubSource(repos=[REPO]).fetch(SearchQuery())


@respx.mock
def test_token_is_sent_only_when_set():
    route = respx.get(ISSUES_URL).mock(return_value=httpx.Response(200, json=[]))
    GitHubSource(repos=[REPO]).fetch(SearchQuery())
    GitHubSource(repos=[REPO], token="t0k").fetch(SearchQuery())
    assert "authorization" not in route.calls[0].request.headers
    assert route.calls[1].request.headers["authorization"] == "Bearer t0k"
