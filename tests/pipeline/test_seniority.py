import pytest

from jobscout.models import Job, UserPreferences
from jobscout.pipeline.filters import job_matches_preferences


def job(title: str, tags: list[str] | None = None, **raw) -> Job:
    return Job(
        source="t", external_id="1", title=title, company="A", url="u", description="d",
        content_hash="h", remote=True, tags=tags or [], raw=raw,
    )  # fmt: skip


def shown(level: str | None, posting: Job, **prefs) -> bool:
    seniority = [level] if level else []
    return job_matches_preferences(
        posting, UserPreferences(user_id=1, search_id=1, seniority=seniority, **prefs)
    )


@pytest.mark.parametrize(
    "title",
    [
        "Engenheiro de IA Sênior | Remoto",
        "Engenheiro(a) de IA Sr.",
        "DESENVOLVEDOR SR - FOCO EM QUALIDADE DE IA",
        "Senior AI Product Engineer, Fullstack",
        "Engenheiro de IA Especialista",
        "Staff AI Engineer",
        "Distinguished Engineer – AI",
        "Tech Lead na MilkBox",
        "CTO / Head de Tecnologia",
        "Software Engineering Manager",
        "Líder Técnico de Dados",
    ],
)
def test_a_junior_never_sees_a_senior_job(title):
    assert not shown("junior", job(title))


@pytest.mark.parametrize(
    "title",
    [
        "AI Engineer Jr. · Python",
        "Estágio em Engenharia de IA",
        "AI Builder Pleno (Engenheiro de IA Pleno)",
        "Back-end developer Node.js Pleno/Sênior",  # open to a pleno too
        "Desenvolvedor Semi-Senior",
        "Software Engineer, Early Career",
        "Engenheiro(a) de Software Back-end IA",  # says no level: no evidence to hide it
        "Lead Generation Analyst",
    ],
)
def test_a_junior_sees_one_level_up_one_down_and_what_states_none(title):
    assert shown("junior", job(title))


@pytest.mark.parametrize(
    ("wanted", "seen"),
    [
        ("intern", ["intern", "junior"]),
        ("junior", ["intern", "junior", "pleno"]),
        ("mid", ["junior", "pleno", "senior"]),
        ("senior", ["pleno", "senior", "lead"]),
        (None, ["intern", "junior", "pleno", "senior", "lead"]),
        ("wizard", ["intern", "junior", "pleno", "senior", "lead"]),
    ],
)
def test_each_level_reaches_one_step_each_way(wanted, seen):
    levels = ["intern", "junior", "pleno", "senior", "lead"]
    assert [level for level in levels if shown(wanted, job(f"Dev {level}"))] == seen


@pytest.mark.parametrize(
    ("posting", "expected"),
    [
        (job("AI Engineer", seniority=["Senior"]), False),
        (job("AI Engineer", seniority=["Manager"]), False),
        (job("AI Engineer", seniority=["Mid-level", "Senior"]), True),
        (job("AI Engineer", seniority=["Entry-level"]), True),
        (job("AI Engineer", job_level="mid-senior level"), True),
        (job("AI Engineer", job_level="director"), False),
        (job("AI Engineer", job_level="not applicable"), True),
        (job("AI Engineer", job_level=None), True),
        (job("Dev Java", tags=["Sênior", "Java"]), False),
        (job("Dev Java", tags=["Pleno", "Sênior"]), True),
        (job("AI Engineer Júnior", seniority=["Senior"]), True),  # the title wins
    ],
)
def test_the_board_s_own_level_counts_when_the_title_has_none(posting, expected):
    assert shown("junior", posting) is expected


def test_a_word_of_the_wanted_role_is_not_a_level():
    posting = job("Especialista em Marketing")
    assert not shown("junior", posting)
    assert shown("junior", posting, search_terms=["especialista em marketing"])


def test_a_stored_senior_exclusion_does_not_hide_a_job_open_to_a_pleno():
    # Older searches stored these words for a junior; the level rule has replaced them.
    words = ["senior", "sr", "lead", "staff", "principal"]
    assert shown("junior", job("Dev Pleno/Senior"), excluded_keywords=words)
    assert not shown("junior", job("Dev Sênior"), excluded_keywords=words)


def test_an_exclusion_the_user_asked_for_still_holds_within_reach():
    assert not shown("junior", job("Dev Pleno"), excluded_keywords=["pleno"])
    assert not shown("mid", job("Dev Sênior"), excluded_keywords=["senior"])
