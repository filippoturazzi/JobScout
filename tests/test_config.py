import pytest
from pydantic import ValidationError

from jobscout.config import Settings, get_settings


def test_defaults_work_without_env():
    s = Settings(_env_file=None)
    assert s.database_url == "sqlite:///./jobscout.db"
    assert s.source_names == ["himalayas", "remotive", "linkedin", "indeed", "github"]
    assert s.arbeitnow_max_pages == 2
    assert s.inactive_after_days == 14


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("SOURCES", "arbeitnow, remoteok ,")
    monkeypatch.setenv("ARBEITNOW_MAX_PAGES", "5")
    s = Settings(_env_file=None)
    assert s.database_url == "sqlite://"
    assert s.source_names == ["arbeitnow", "remoteok"]
    assert s.arbeitnow_max_pages == 5


def test_get_settings_is_cached():
    get_settings.cache_clear()
    assert get_settings() is get_settings()


def test_matching_defaults():
    s = Settings(_env_file=None)
    # Chat provider and model follow LLM_API_KEY unless set; embeddings default to Gemini.
    assert s.llm_provider is None
    assert s.llm_model is None
    assert s.llm_api_key is None
    assert s.embedding_provider == "google"
    assert s.embedding_model is None
    assert s.embedding_dim == 768
    assert s.similarity_threshold == 0.45
    # Sized to the free tier's ~30k embedding tokens/min: the vector is built from the
    # short `job_embedding_text` (~175 tokens), not the full posting. See matching.py.
    assert s.max_embeddings_per_run == 100
    # Sized to the free tier's 20 requests a day, with one left for the search's term extraction.
    assert s.max_llm_evaluations_per_run == 15


def test_matching_settings_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("SIMILARITY_THRESHOLD", "0.5")
    monkeypatch.setenv("MAX_LLM_EVALUATIONS_PER_RUN", "3")
    s = Settings(_env_file=None)
    assert s.llm_provider == "ollama"
    assert s.similarity_threshold == 0.5
    assert s.max_llm_evaluations_per_run == 3


def test_scheduler_settings_have_operator_defaults(monkeypatch):
    monkeypatch.delenv(
        "SCHEDULER_ENABLED", raising=False
    )  # conftest disables it for the whole suite
    settings = Settings(_env_file=None)

    assert settings.scheduler_enabled is False
    assert settings.ingest_interval_minutes == 60
    assert settings.match_interval_minutes == 15
    assert settings.scheduler_jitter_seconds == 30
    assert settings.run_retention_days == 30
    assert settings.max_backoff_ticks == 6


def test_scheduler_can_be_disabled_by_env(monkeypatch):
    monkeypatch.setenv("SCHEDULER_ENABLED", "true")
    assert Settings(_env_file=None).scheduler_enabled is True

    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    assert Settings(_env_file=None).scheduler_enabled is False


def test_log_level_is_case_insensitive():
    assert Settings(_env_file=None, log_level="info").log_level == "INFO"


@pytest.mark.parametrize("bad", ["chatty", "", "20"])
def test_invalid_log_level_names_the_valid_values(bad):
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, log_level=bad)

    message = str(excinfo.value)
    assert "WARNING" in message and "CRITICAL" in message


@pytest.mark.parametrize("name", ["ingest_interval_minutes", "match_interval_minutes"])
@pytest.mark.parametrize("bad", [0, -5])
def test_intervals_below_one_minute_are_rejected(name, bad):
    """0 would be coerced by APScheduler into a one-second interval against a public API."""
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, **{name: bad})

    assert name in str(excinfo.value)
    assert "greater than or equal to 1" in str(excinfo.value)


@pytest.mark.parametrize(
    "name", ["scheduler_jitter_seconds", "run_retention_days", "max_backoff_ticks"]
)
def test_counters_reject_negatives_but_accept_zero(name):
    assert getattr(Settings(_env_file=None, **{name: 0}), name) == 0
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{name: -1})


def test_valid_intervals_are_accepted():
    s = Settings(_env_file=None, ingest_interval_minutes=1, match_interval_minutes=240)

    assert (s.ingest_interval_minutes, s.match_interval_minutes) == (1, 240)


def test_intervals_parse_as_integers_from_the_environment(monkeypatch):
    monkeypatch.setenv("INGEST_INTERVAL_MINUTES", "120")
    monkeypatch.setenv("MATCH_INTERVAL_MINUTES", "5")

    s = Settings(_env_file=None)

    assert (s.ingest_interval_minutes, s.match_interval_minutes) == (120, 5)


def test_an_interval_of_zero_from_the_environment_is_rejected(monkeypatch):
    monkeypatch.setenv("INGEST_INTERVAL_MINUTES", "0")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_notifier_settings_have_operator_defaults():
    settings = Settings(_env_file=None)

    assert settings.smtp_host is None
    assert settings.smtp_port == 587
    assert settings.smtp_starttls is True
    assert settings.digest_hour == 9
    assert settings.digest_interval_minutes == 60


def test_digest_hour_must_be_a_real_hour():
    """A typo here silently moves the daily send, so reject it loudly instead."""
    for bad in (-1, 24):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, digest_hour=bad)


def test_digest_interval_must_be_at_least_one_minute():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, digest_interval_minutes=0)


def test_the_default_sources_are_all_registered():
    from jobscout.sources.registry import SOURCE_FACTORIES

    assert set(Settings(_env_file=None).source_names) <= set(SOURCE_FACTORIES)


def test_no_proxy_is_configured_by_default():
    assert Settings(_env_file=None).jobspy_proxy_list == []


def test_proxies_are_split_and_stripped():
    settings = Settings(_env_file=None, jobspy_proxies="user:pass@host:1, localhost ,")
    assert settings.jobspy_proxy_list == ["user:pass@host:1", "localhost"]


def test_the_scraped_volume_defaults_are_the_polite_ones():
    settings = Settings(_env_file=None)
    assert (settings.jobspy_results_wanted, settings.jobspy_max_terms) == (10, 3)
    assert settings.jobspy_hours_old == 168


def test_the_github_source_needs_nothing_set():
    settings = Settings(_env_file=None, github_token=None)
    assert settings.github_job_repo_list == ["backend-br/vagas", "frontendbr/vagas"]


def test_job_repos_must_be_owner_slash_repo():
    with pytest.raises(ValidationError, match="owner/repo"):
        Settings(_env_file=None, github_job_repos="backend-br")
