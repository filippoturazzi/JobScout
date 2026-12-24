"""Hits the real GitHub API. Run explicitly: ``uv run pytest -m integration``."""

import pytest

from jobscout.config import Settings
from jobscout.sources.base import SearchQuery
from jobscout.sources.github import GitHubSource

pytestmark = pytest.mark.integration


def test_live_fetch_returns_well_formed_jobs():
    jobs = GitHubSource(repos=Settings(_env_file=None).github_job_repo_list).fetch(SearchQuery())
    assert jobs
    for job in jobs:
        assert job.title and job.description and job.url.startswith("https://github.com/")
