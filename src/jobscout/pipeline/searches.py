"""Saved searches: one profile (its preferences) and one conversation each, per user."""

import re

from langchain_core.language_models import BaseChatModel
from sqlmodel import Session, col, delete, desc, func, select

from jobscout.config import Settings
from jobscout.matching.llm import resolve_chat
from jobscout.matching.resume import read_resume
from jobscout.matching.terms import ExtractedProfile, read_profile
from jobscout.models import Match, Search, SearchJob, UserPreferences
from jobscout.models.base import utcnow
from jobscout.pipeline import conversation as conv
from jobscout.pipeline.conversation import Answer, Conversation, QuestionId, Resume
from jobscout.pipeline.resume_file import clean_resume, remove_contacts
from jobscout.pipeline.run import save_preferences


class SearchNotFoundError(LookupError):
    """The search does not exist, or belongs to another user."""


def add_search(session: Session, user_id: int, title: str, paragraph: str = "") -> Search:
    search = Search(user_id=user_id, title=title)
    session.add(search)
    session.flush()
    assert search.id is not None
    session.add(UserPreferences(user_id=user_id, search_id=search.id, profile_summary=paragraph))
    session.commit()
    session.refresh(search)
    return search


def get_search(session: Session, user_id: int, search_id: int) -> Search:
    search = session.get(Search, search_id)
    if search is None or search.user_id != user_id:
        raise SearchNotFoundError(f"No search {search_id} for user_id={user_id}")
    return search


def list_searches(session: Session, user_id: int) -> list[Search]:
    statement = (
        select(Search)
        .where(col(Search.user_id) == user_id)
        .order_by(desc(col(Search.last_used_at)), desc(col(Search.id)))
    )
    return list(session.exec(statement).all())


def match_counts(session: Session, user_id: int) -> dict[int, int]:
    """Per search, the jobs it scored that the user has not dismissed (the sidebar's count)."""
    rows = session.exec(
        select(Match.search_id, func.count())
        .where(
            col(Match.user_id) == user_id,
            col(Match.score).is_not(None),
            col(Match.status) != "dismissed",
        )
        .group_by(col(Match.search_id))
    ).all()
    return {search_id: count for search_id, count in rows}


def latest_search(session: Session, user_id: int) -> Search | None:
    return session.exec(
        select(Search)
        .where(col(Search.user_id) == user_id)
        .order_by(desc(col(Search.last_used_at)), desc(col(Search.id)))
    ).first()


def record_fetched(session: Session, search_id: int, job_ids: list[int]) -> int:
    """Note that this search fetched these jobs. Returns how many pairs were new."""
    wanted = list(dict.fromkeys(job_ids))
    known: set[int] = set()
    for start in range(0, len(wanted), 500):
        chunk = wanted[start : start + 500]
        known.update(
            session.exec(
                select(SearchJob.job_id).where(
                    SearchJob.search_id == search_id, col(SearchJob.job_id).in_(chunk)
                )
            ).all()
        )
    new = [job_id for job_id in wanted if job_id not in known]
    session.add_all(SearchJob(search_id=search_id, job_id=job_id) for job_id in new)
    session.commit()
    return len(new)


def touch(session: Session, search: Search) -> None:
    search.last_used_at = utcnow()
    session.add(search)
    session.commit()


def delete_search(session: Session, user_id: int, search_id: int) -> None:
    """Remove a search with its matches, fetched-job links and preferences. The jobs stay."""
    search = get_search(session, user_id, search_id)
    session.exec(delete(Match).where(col(Match.search_id) == search_id))
    session.exec(delete(SearchJob).where(col(SearchJob.search_id) == search_id))
    session.exec(delete(UserPreferences).where(col(UserPreferences.search_id) == search_id))
    session.delete(search)
    session.commit()


TITLE_MAX = 120


def rename_search(session: Session, user_id: int, search_id: int, name: str) -> Search:
    """Give the search the user's own title, kept through later changes. Not a use: the
    search keeps its place in the list."""
    clean = " ".join(name.split())
    if not clean:
        raise ValueError("A title cannot be blank.")
    if len(clean) > TITLE_MAX:
        raise ValueError(f"A title has at most {TITLE_MAX} characters.")
    search = get_search(session, user_id, search_id)
    named = conversation_of(search).model_copy(update={"name": clean})
    search.conversation = named.model_dump(mode="json")
    search.title = clean
    session.add(search)
    session.commit()
    session.refresh(search)
    return search


def conversation_of(search: Search) -> Conversation:
    return Conversation.model_validate(search.conversation)


def save_conversation(session: Session, search: Search, conversation: Conversation) -> Search:
    search.conversation = conversation.model_dump(mode="json")
    search.title = conv.title(conversation)
    session.add(search)
    session.commit()
    touch(session, search)
    session.refresh(search)
    return search


def _read(c: Conversation, chat: BaseChatModel, locale: str) -> Conversation:
    """Read the résumé, unless it already was, and all the typed text.

    Any failure is kept on the conversation, not raised.
    """
    try:
        if c.resume is not None and not c.resume.summary:
            reading = read_resume(c.resume.text, chat, locale)
            summary = remove_contacts(reading.summary)  # in case the model repeated one
            c = conv.with_resume_reading(c, reading.model_copy(update={"summary": summary}))
        text = conv.full_text(c)
        if c.resume is not None and not text.strip():
            return conv.with_reading(c, ExtractedProfile())
        return conv.with_reading(c, read_profile(text, chat))
    except Exception as exc:
        return conv.with_reading_error(c, f"{type(exc).__name__}: {exc}")


def create_search(
    session: Session, settings: Settings, user_id: int, paragraph: str, chat: BaseChatModel
) -> Search:
    """A new search from a paragraph, read once. Writes nothing without a provider key."""
    resolve_chat(settings)  # raises MissingProviderError, saying what to set
    if not paragraph.strip():
        raise ValueError("The profile paragraph is empty; there is nothing to search for.")
    search = add_search(session, user_id, conv.title(Conversation(paragraph=paragraph)), paragraph)
    return save_conversation(session, search, _read(Conversation(paragraph=paragraph), chat, "en"))


FILENAME_MAX = 120


def _filename(given: str) -> str:
    """The upload's name without any path or control character, for display only."""
    name = "".join(ch for ch in re.split(r"[\\/]", given)[-1] if ch.isprintable()).strip()
    return name[-FILENAME_MAX:] or "cv"


def create_search_from_resume(
    session: Session,
    settings: Settings,
    user_id: int,
    data: bytes,
    filename: str,
    text: str,
    chat: BaseChatModel,
    locale: str,
) -> Search:
    """A new search from a résumé file and optional text. Raises ``ResumeError`` for a file it
    cannot read, before writing anything. The file is not kept, only its text without contacts."""
    resolve_chat(settings)  # raises MissingProviderError, saying what to set
    resume = Resume(filename=_filename(filename), text=clean_resume(data, filename))
    c = Conversation(paragraph=text.strip(), resume=resume)
    # No profile text yet: the scoring has nothing to use until the questions are answered.
    search = add_search(session, user_id, conv.title(c))
    return save_conversation(session, search, _read(c, chat, locale))


def answer_question(
    session: Session, user_id: int, search_id: int, question: QuestionId, answer: Answer
) -> Search:
    search = get_search(session, user_id, search_id)
    return save_conversation(
        session, search, conv.answer(conversation_of(search), question, answer)
    )


def refine(
    session: Session,
    user_id: int,
    search_id: int,
    text: str,
    chat: BaseChatModel,
    locale: str = "en",
) -> Search:
    """Add text to the paragraph and read it all again. Never runs the search."""
    search = get_search(session, user_id, search_id)
    refined = conv.with_refinement(conversation_of(search), text)
    return save_conversation(session, search, _read(refined, chat, locale))


def reread(
    session: Session, user_id: int, search_id: int, chat: BaseChatModel, locale: str = "en"
) -> Search:
    """ "Try again" after a failed reading."""
    search = get_search(session, user_id, search_id)
    return save_conversation(session, search, _read(conversation_of(search), chat, locale))


def confirm(session: Session, settings: Settings, user_id: int, search_id: int) -> UserPreferences:
    """Save what the conversation decided as the search's preferences."""
    search = get_search(session, user_id, search_id)
    c = conversation_of(search)
    changes = conv.to_preferences(c)  # raises QuestionsPendingError
    prefs, _ = save_preferences(session, settings, search_id, changes)
    save_conversation(session, search, c.model_copy(update={"confirmed": True}))
    return prefs
