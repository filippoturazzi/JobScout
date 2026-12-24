"""Reads the invented résumé with the configured model. Run: ``uv run pytest -m integration``."""

import pytest

from jobscout.config import Settings
from jobscout.matching.llm import MissingProviderError, chat_model
from jobscout.matching.resume import read_resume
from jobscout.pipeline.resume_file import clean_resume
from tests import resumes

pytestmark = pytest.mark.integration


def test_a_real_model_reads_a_resume():
    try:
        chat = chat_model(Settings())
    except MissingProviderError as exc:
        pytest.skip(str(exc))
    reading = read_resume(clean_resume(resumes.pdf(), "cv.pdf"), chat, "pt-BR")
    assert len(reading.summary.split()) > 30
    assert any("sql" in skill.lower() for skill in reading.skills)
    assert reading.roles
    assert "joana" not in reading.summary.lower()
