import logging

import pytest

from jobscout.matching.resume import ResumeReading, ResumeRole
from tests import resumes
from tests.api.conftest import reading

READ = ResumeReading(
    summary="Support analyst for 4 years, studying data.",
    skills=["SQL", "Power BI"],
    roles=[ResumeRole(name="Data Analyst", terms=["data analyst"])],
)


def _post(client, data=None, filename="cv.pdf", **form):
    files = {"file": (filename, resumes.pdf() if data is None else data)}
    return client.post("/searches/from-resume", files=files, data=form)


def test_a_resume_creates_a_search_that_asks_the_role(client, chat):
    chat.results = [READ]
    response = _post(client)
    assert response.status_code == 201
    body = response.json()
    assert body["paragraph"] == ""
    assert body["resume"] == {"filename": "cv.pdf", "roles": ["Data Analyst"]}
    assert body["question"]["id"] == "role"
    assert body["question"]["options"] == [{"choice": "role", "value": "Data Analyst"}]
    assert client.get(f"/searches/{body['id']}").json() == body


def test_text_sent_with_the_file_skips_what_it_states(client, chat):
    chat.results = [READ, reading()]
    body = _post(client, text="junior ai engineer, remote, Portugal").json()
    assert body["question"] is None
    assert body["paragraph"] == "junior ai engineer, remote, Portugal"
    assert body["summary"]["role"] == "ai engineer"


def test_the_role_is_answered_like_any_question(client, chat):
    chat.results = [READ]
    search_id = _post(client).json()["id"]
    body = client.post(
        f"/searches/{search_id}/answers",
        json={"question": "role", "choice": "role", "values": ["Data Analyst"]},
    ).json()
    assert body["asked"] == ["role"]
    assert body["question"]["id"] == "level"


def test_the_text_that_was_sent_can_be_read(client, chat):
    chat.results = [READ]
    body = client.get(f"/searches/{_post(client).json()['id']}/resume").json()
    assert body["filename"] == "cv.pdf"
    assert "Power BI" in body["text"]
    assert "@" not in body["text"]


def test_a_search_with_no_resume_has_none(client, chat):
    body = client.post("/searches", json={"paragraph": "ai engineer"}).json()
    assert body["resume"] is None
    assert client.get(f"/searches/{body['id']}/resume").status_code == 404
    assert client.get("/searches/999/resume").status_code == 404


@pytest.mark.parametrize(
    ("data", "filename", "code"),
    [
        (b"x" * 300, "cv.png", "resume_unsupported"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "cv.doc", "resume_old_doc"),
        (b"x" * (5 * 1024 * 1024 + 1), "cv.txt", "resume_too_large"),
        (resumes.pdf(password="secret"), "cv.pdf", "resume_protected"),
        (b"%PDF broken", "cv.pdf", "resume_unreadable"),
        (resumes.pdf(lines=[]), "cv.pdf", "resume_no_text"),
    ],
    ids=lambda value: value if isinstance(value, str) else "file",
)
def test_a_file_that_cannot_be_used_is_refused_and_saves_nothing(
    client, chat, data, filename, code
):
    response = _post(client, data, filename)
    assert response.status_code == 422
    assert response.json()["code"] == code
    assert client.get("/searches").json() == []
    assert chat.calls == 0


def test_without_a_key_nothing_is_read(client, chat, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    response = _post(client)
    assert response.status_code == 409
    assert response.json()["code"] == "no_llm_key"


def test_the_logs_carry_neither_the_name_nor_the_content(client, chat, caplog):
    chat.results = [READ]
    with caplog.at_level(logging.DEBUG):
        _post(client, filename="joana-cv.pdf")
        _post(client, b"%PDF broken", "joana-cv.pdf")
    assert "joana" not in caplog.text.lower()
    assert "Power BI" not in caplog.text


def test_deleting_the_search_deletes_the_resume(client, chat):
    chat.results = [READ]
    search_id = _post(client).json()["id"]
    assert client.delete(f"/searches/{search_id}").status_code == 204
    assert client.get(f"/searches/{search_id}/resume").status_code == 404
