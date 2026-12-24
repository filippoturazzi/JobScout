import pytest
from sqlmodel import Session, select

from jobscout.config import Settings
from jobscout.matching.resume import ResumeReading, ResumeRole
from jobscout.matching.terms import ExtractedProfile, _LLMOutput
from jobscout.models import Search
from jobscout.pipeline import conversation as conv
from jobscout.pipeline import searches as svc
from jobscout.pipeline.conversation import Answer, Conversation, Resume
from jobscout.pipeline.resume_file import ResumeError
from jobscout.pipeline.users import get_or_create_default_user
from tests import resumes
from tests.matching.fakes import CountingChatModel

READ = ResumeReading(
    summary="Support analyst for 4 years, studying data.",
    skills=["SQL", "Power BI"],
    roles=[
        ResumeRole(name="Data Analyst", terms=["data analyst", "bi analyst"]),
        ResumeRole(name="Support Analyst", terms=["support analyst"]),
    ],
)
SETTINGS = Settings(_env_file=None, llm_provider="google", google_api_key="test")


def _resume(**kw) -> Resume:
    return Resume(filename="cv_joana.pdf", text="clean text", **{**READ.model_dump(), **kw})


def _c(paragraph: str = "", resume: Resume | None = None, **reading) -> Conversation:
    return Conversation(
        paragraph=paragraph, resume=resume or _resume(), reading=ExtractedProfile(**reading)
    )


def _role(c: Conversation, value: str) -> Conversation:
    return conv.answer(c, "role", Answer(choice="role", values=[value]))


# --- The conversation -------------------------------------------------------------------


def test_a_resume_alone_asks_role_level_mode_and_place_but_not_skills():
    c = _c()
    assert conv.pending(c) == ["role", "level", "work_modes", "country"]
    question = conv.current_question(c)
    assert (question.id, question.position, question.total) == ("role", 1, 4)
    assert question.typed
    assert [(o.choice, o.value) for o in question.options] == [
        ("role", "Data Analyst"),
        ("role", "Support Analyst"),
    ]


def test_a_suggested_role_searches_with_its_own_terms():
    c = _role(_c(), "data analyst")
    assert conv.summary(c).terms == ["Data Analyst", "bi analyst"]
    assert c.asked == ["role"]
    assert conv.current_question(c).id == "level"
    assert conv.current_question(c).position == 2


def test_a_typed_role_searches_with_what_was_typed():
    assert conv.summary(_role(_c(), "qa engineer, tester")).terms == ["qa engineer", "tester"]


def test_what_was_typed_with_the_file_skips_its_questions():
    c = _c(
        "junior data analyst, remote, Brazil",
        terms=["data analyst"],
        seniority=["junior"],
        stated_work_modes=["remote"],
        stated_regions=["Brazil"],
    )
    assert conv.pending(c) == []
    # An edit of a role nobody asked about is not a question of the transcript.
    assert _role(c, "bi analyst").asked == []


@pytest.mark.parametrize(
    "terms", [["remote", "junior"], ["junior remoto"], ["Brazil"], ["Recife"], ["Python"]]
)
def test_a_level_a_mode_a_place_or_a_skill_is_not_a_role(terms):
    c = _c("x", terms=terms, stated_regions=["Recife", "Brazil"], required_skills=["Python"])
    assert conv.pending(c)[0] == "role"
    assert conv.summary(c).terms == []


def test_a_role_typed_beside_a_skill_keeps_both_terms():
    c = _c("x", terms=["data analyst", "SQL", "junior"], required_skills=["SQL"])
    assert conv.summary(c).terms == ["data analyst", "SQL"]


def test_without_a_resume_the_terms_are_untouched():
    c = Conversation(paragraph="x", reading=ExtractedProfile(terms=["python"]))
    assert conv.summary(c).terms == ["python"]
    assert conv.question_for(c, "role").options == []


def test_the_skills_shown_come_from_the_resume_until_the_user_says_otherwise():
    assert conv.summary(_c()).skills == ["SQL", "Power BI"]
    assert conv.summary(_c("x", required_skills=["Excel"])).skills == ["Excel"]
    edited = conv.answer(_c(), "skills", Answer(choice="pick", values=["Python"]))
    assert conv.summary(edited).skills == ["Python"]


def _ready(**kw) -> Conversation:
    c = _role(_c(**kw), "Data Analyst")
    c = conv.answer(c, "level", Answer(choice="junior"))
    c = conv.answer(c, "work_modes", Answer(choice="pick", values=["remote"]))
    return conv.answer(c, "location", Answer(choice="anywhere"))


def test_the_scoring_sees_the_summary_never_the_full_resume():
    prefs = conv.to_preferences(_ready(paragraph="I like dashboards"))
    text = str(prefs["profile_summary"])
    assert text.startswith("Support analyst for 4 years, studying data.")
    assert "Skills: SQL, Power BI." in text
    assert "I like dashboards" in text
    assert "Target role: Data Analyst" in text
    assert "clean text" not in text
    # "Required" would cost points on every job that does not ask for each of them.
    assert prefs["required_skills"] == []
    assert prefs["search_terms"] == ["Data Analyst", "bi analyst"]


def test_skills_the_user_picked_are_required():
    c = conv.answer(_ready(), "skills", Answer(choice="pick", values=["SQL"]))
    assert conv.to_preferences(c)["required_skills"] == ["SQL"]


def test_the_title_is_the_file_name_until_there_is_a_role():
    assert conv.title(_c()) == "cv_joana"
    assert conv.title(_c("remote")) == "cv_joana"
    assert conv.title(_ready()) == "Junior Data Analyst"


def test_a_conversation_saved_before_resumes_still_loads():
    assert Conversation.model_validate({"paragraph": "x"}).resume is None


# --- Saved searches ---------------------------------------------------------------------


@pytest.fixture
def user_id(session: Session) -> int:
    user = get_or_create_default_user(session)
    assert user.id is not None
    return user.id


def _create(session, user_id, chat, text="", data=None, filename="cv.pdf"):
    return svc.create_search_from_resume(
        session, SETTINGS, user_id, data or resumes.pdf(), filename, text, chat, "pt-BR"
    )


def test_a_resume_alone_costs_one_reading(session, user_id):
    chat = CountingChatModel(results=[READ])
    search = _create(session, user_id, chat)
    c = svc.conversation_of(search)
    assert chat.calls == 1
    assert c.resume.summary == READ.summary
    assert c.reading == ExtractedProfile()
    assert not [x for x in resumes.CONTACTS if x.lower() in str(search.conversation).lower()]


def test_text_typed_with_the_file_is_read_too(session, user_id):
    chat = CountingChatModel(results=[READ, _LLMOutput(terms=["data analyst"])])
    c = svc.conversation_of(_create(session, user_id, chat, "data analyst"))
    assert chat.calls == 2
    assert c.paragraph == "data analyst"
    assert conv.summary(c).terms == ["data analyst"]


def test_a_contact_the_model_repeats_is_removed(session, user_id):
    leaky = READ.model_copy(update={"summary": "Data person, reach joana@example.com today."})
    c = svc.conversation_of(_create(session, user_id, CountingChatModel(results=[leaky])))
    assert "@" not in c.resume.summary


def test_a_file_that_cannot_be_read_saves_nothing(session, user_id):
    chat = CountingChatModel(results=[READ])
    with pytest.raises(ResumeError):
        _create(session, user_id, chat, data=b"%PDF broken")
    assert chat.calls == 0
    assert session.exec(select(Search)).all() == []


def test_a_failed_reading_keeps_the_text_and_try_again_reads_it(session, user_id):
    search = _create(session, user_id, CountingChatModel(error=RuntimeError("quota")))
    c = svc.conversation_of(search)
    assert "quota" in c.reading_error
    assert "Power BI" in c.resume.text
    again = svc.reread(session, user_id, search.id, CountingChatModel(results=[READ]), "en")
    c = svc.conversation_of(again)
    assert c.reading_error is None
    assert conv.current_question(c).id == "role"


def test_a_resume_already_read_is_not_sent_again(session, user_id):
    class FailsSecond(CountingChatModel):
        def with_structured_output(self, schema):
            self.error = RuntimeError("quota") if schema is not ResumeReading else None
            return super().with_structured_output(schema)

    search = _create(session, user_id, FailsSecond(results=[READ]), "data analyst")
    assert "quota" in svc.conversation_of(search).reading_error
    chat = CountingChatModel(results=[_LLMOutput(terms=["data analyst"])])
    svc.reread(session, user_id, search.id, chat, "en")
    svc.refine(session, user_id, search.id, "remote", chat, "en")
    assert ResumeReading not in chat.schemas
    assert chat.calls == 2


def test_the_file_name_is_only_a_name(session, user_id):
    chat = CountingChatModel(results=[READ])
    for given, kept in (("C:\\cvs\\a.pdf", "a.pdf"), ("../../b\x00.pdf", "b.pdf"), ("", "cv")):
        c = svc.conversation_of(_create(session, user_id, chat, filename=given))
        assert c.resume.filename == kept


def test_a_portuguese_role_keeps_its_small_words_small():
    assert conv.title(_role(_c(), "analista de dados")) == "Analista de Dados"
