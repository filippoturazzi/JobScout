"""How far a job's level is from the one the user wants.

The rule: the wanted level, one step up and one step down. A junior sees internships, junior
and mid jobs, never a senior one. Hiding a job takes evidence, so a posting that states no
level stays, and one open to several ("Pleno/Sênior") stays while any of them is in reach.
"""

import re
from collections.abc import Iterable

from jobscout.models import Job, UserPreferences
from jobscout.sources.text import fold

INTERN, JUNIOR, MID, SENIOR, LEAD = range(5)

# These read folded text (lower case, no accents).
_LEVELS: dict[int, re.Pattern[str]] = {
    INTERN: re.compile(
        r"\b(?:intern|interns|internship|estagio|estagiari[oa]|trainee|aprendiz|apprentice"
        r"|werkstudent|praktikum|praktikant)\b"
    ),
    JUNIOR: re.compile(r"\b(?:junior|jr|entry[- ]level|early[- ]career|new[- ]grad)\b"),
    MID: re.compile(
        r"\b(?:mid(?![- ]?market)|middle|pleno|plena|semi[- ]?senior|ssr|intermediate)\b"
    ),
    SENIOR: re.compile(r"(?<!semi)(?<!semi[- ])\b(?:senior|sr)\b"),
    LEAD: re.compile(
        r"\b(?:lead(?![- ]gen)|staff|principal|distinguished|head|cto|chief|director|diretora?"
        r"|lider|especialista|coordenadora?|gerente|engineering manager)\b"
    ),
}
# Only as a board's own level field: in a title "manager" is often the role itself.
_BOARD_LEAD = {"manager", "executive"}


def levels_in(text: str) -> set[int]:
    """Every level ``text`` names."""
    folded = fold(text)
    return {level for level, pattern in _LEVELS.items() if pattern.search(folded)}


def _board_levels(job: Job) -> set[int]:
    """The level the board states: Himalayas' list, LinkedIn's field, GitHub's labels."""
    stated: list[object] = []
    for key in ("seniority", "job_level"):
        value = job.raw.get(key)
        stated += value if isinstance(value, list) else [value]
    words = [word for word in (*stated, *job.tags) if isinstance(word, str)]
    levels = {level for word in words for level in levels_in(word)}
    if any(fold(word) in _BOARD_LEAD for word in stated if isinstance(word, str)):
        levels.add(LEAD)
    return levels


def _reach(seniority: Iterable[str]) -> set[int]:
    """The levels within one step of the wanted ones; empty when none is known."""
    wanted = {level for word in seniority for level in levels_in(word)}
    return {level + step for level in wanted for step in (-1, 0, 1)}


def passes_seniority(job: Job, prefs: UserPreferences) -> bool:
    reach = _reach(prefs.seniority)
    if not reach:
        return True
    levels = levels_in(job.title)
    if LEAD in levels and LEAD in levels_in(" ".join([*prefs.search_terms, *prefs.titles])):
        levels.discard(LEAD)  # "especialista em marketing": part of the role, not a level
        return not levels or bool(levels & reach)
    levels = levels or _board_levels(job)
    return not levels or bool(levels & reach)


def is_covered(keyword: str, prefs: UserPreferences) -> bool:
    """True for an excluded word that is a level already out of reach ("senior", for a junior).

    ``passes_seniority`` judges those better: the bare word would also hide "Pleno/Senior".
    """
    levels = levels_in(keyword)
    reach = _reach(prefs.seniority)
    return bool(levels and reach) and not levels & reach
