import pytest

from jobscout.matching.resume import ResumeReading, ResumeRole, read_resume
from tests.matching.fakes import CountingChatModel


class RecordingChat(CountingChatModel):
    """Keeps the messages, to check what a provider would receive."""

    def __init__(self, result: ResumeReading) -> None:
        super().__init__(results=[result])
        self.sent = ""

    def with_structured_output(self, schema):
        runnable = super().with_structured_output(schema)
        invoke = runnable.invoke

        def record(messages):
            self.sent = "\n".join(str(m.content) for m in messages)
            return invoke(messages)

        runnable.invoke = record
        return runnable


def _reading(**kw) -> ResumeReading:
    fields = {
        "summary": "Support analyst, 4 years, moving to data.",
        "skills": ["SQL", "Power BI"],
        "roles": [ResumeRole(name="Data Analyst", terms=["data analyst", "bi analyst"])],
    }
    return ResumeReading(**{**fields, **kw})


def test_the_reading_comes_back_and_costs_one_call():
    chat = RecordingChat(_reading())
    assert read_resume("a résumé", chat, "en") == _reading()
    assert chat.calls == 1
    assert "a résumé" in chat.sent


@pytest.mark.parametrize(
    ("locale", "language"), [("pt-BR", "Brazilian Portuguese"), ("en", "English")]
)
def test_the_language_of_the_page_is_asked_for(locale, language):
    chat = RecordingChat(_reading())
    read_resume("a résumé", chat, locale)
    assert language in chat.sent


def test_lists_are_capped_and_deduplicated():
    reading = read_resume(
        "a résumé",
        CountingChatModel(
            results=[
                _reading(
                    skills=["SQL", "sql", " ", *[f"skill {n}" for n in range(20)]],
                    roles=[
                        ResumeRole(name="Data Analyst", terms=["a", "A", "b", "c", "d", "e"]),
                        ResumeRole(name="data analyst", terms=["x"]),
                        ResumeRole(name="A Very Long Role Name", terms=["x"]),
                        ResumeRole(name="BI Analyst", terms=["one two three four"]),
                        *[ResumeRole(name=f"Role {n}", terms=[]) for n in range(5)],
                    ],
                )
            ]
        ),
        "en",
    )
    assert len(reading.skills) == 12
    assert reading.skills[:2] == ["SQL", "skill 0"]
    assert [role.name for role in reading.roles] == [
        "Data Analyst",
        "BI Analyst",
        "Role 0",
        "Role 1",
    ]
    assert reading.roles[0].terms == ["a", "b", "c", "d"]
    assert reading.roles[1].terms == []


def test_a_comma_in_a_role_name_cannot_split_it_later():
    chat = CountingChatModel(results=[_reading(roles=[ResumeRole(name="Analyst, Data", terms=[])])])
    assert read_resume("a résumé", chat, "en").roles[0].name == "Analyst Data"


def test_a_reading_with_no_summary_is_a_failure():
    with pytest.raises(ValueError, match="summary"):
        read_resume("a résumé", CountingChatModel(results=[_reading(summary="  ")]), "en")


def test_a_skill_is_not_a_search_term():
    roles = [ResumeRole(name="Data Analyst", terms=["sql", "bi analyst", "Power BI"])]
    chat = CountingChatModel(results=[_reading(roles=roles)])
    assert read_resume("a résumé", chat, "en").roles[0].terms == ["bi analyst"]
