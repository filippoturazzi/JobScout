"""A search's scored jobs as a formatted Excel workbook, in the user's language."""

import io
from collections.abc import Sequence
from datetime import datetime, time

import xlsxwriter

from jobscout.models import Job, Match
from jobscout.pipeline.filters import work_mode_of

_EN = {
    "sheet": "Jobs",
    "score": "Fit",
    "title": "Job",
    "company": "Company",
    "location": "Location",
    "mode": "Work mode",
    "status": "Status",
    "posted": "Posted",
    "reasoning": "Why this score",
    "matched": "Skills you have",
    "missing": "Skills missing",
    "red_flags": "Watch out",
    "source": "Source",
    "link": "Link",
    "open": "Open job",
    "remote": "Remote",
    "hybrid": "Hybrid",
    "onsite": "On-site",
    "new": "New",
    "saved": "Saved",
    "applied": "Applied",
    "dismissed": "Dismissed",
}
_PT_BR = {
    "sheet": "Vagas",
    "score": "Nota",
    "title": "Vaga",
    "company": "Empresa",
    "location": "Local",
    "mode": "Modelo",
    "status": "Status",
    "posted": "Publicada",
    "reasoning": "Por que essa nota",
    "matched": "Habilidades que você tem",
    "missing": "Habilidades que faltam",
    "red_flags": "Atenção",
    "source": "Fonte",
    "link": "Link",
    "open": "Abrir vaga",
    "remote": "Remoto",
    "hybrid": "Híbrido",
    "onsite": "Presencial",
    "new": "Nova",
    "saved": "Salva",
    "applied": "Candidatada",
    "dismissed": "Dispensada",
}
_LABELS = {"en": _EN, "pt-BR": _PT_BR}
_DATE_FORMATS = {"en": "yyyy-mm-dd", "pt-BR": "dd/mm/yyyy"}
_SOURCE_NAMES = {"linkedin": "LinkedIn", "github": "GitHub"}

# Column and its width in characters.
_COLUMNS = (
    ("score", 8),
    ("title", 38),
    ("company", 22),
    ("location", 24),
    ("mode", 12),
    ("status", 13),
    ("posted", 12),
    ("reasoning", 60),
    ("matched", 28),
    ("missing", 42),
    ("red_flags", 32),
    ("source", 12),
    ("link", 13),
)
# The page's bands (scoreLevel in web/js/format.js), as fill and text colours.
_BANDS = ((65, "#D9F2E3", "#14633A"), (45, "#FCEBCB", "#7A4B00"), (0, "#ECECEE", "#4A4A50"))
_LINE_HEIGHT = 15
_MAX_LINES = 20
# Excel's own limits; past them XlsxWriter would drop the cell.
_MAX_URL = 2079
_MAX_TEXT = 32767


def search_workbook(rows: Sequence[tuple[Match, Job]], locale: str) -> bytes:
    """The rows, in the order given, as the bytes of an .xlsx file."""
    labels = _LABELS.get(locale, _EN)
    out = io.BytesIO()
    book = xlsxwriter.Workbook(out, {"in_memory": True})
    sheet = book.add_worksheet(labels["sheet"])

    base = {"valign": "top", "text_wrap": True, "bottom": 1, "bottom_color": "#E3E3E6"}
    text = book.add_format(base)
    strong = book.add_format(base | {"bold": True})
    date = book.add_format(
        base | {"align": "left", "num_format": _DATE_FORMATS.get(locale, "yyyy-mm-dd")}
    )
    link = book.add_format(base | {"font_color": "#0B66C3", "underline": 1})
    header = book.add_format(
        {"bold": True, "bg_color": "#1C1C1E", "font_color": "#FFFFFF", "valign": "vcenter"}
    )
    bands = [
        (
            floor,
            book.add_format(
                base
                | {"bold": True, "align": "center", "num_format": '0"%"'}
                | {"bg_color": fill, "font_color": ink}
            ),
        )
        for floor, fill, ink in _BANDS
    ]

    column = {key: number for number, (key, _) in enumerate(_COLUMNS)}
    for number, (key, width) in enumerate(_COLUMNS):
        sheet.set_column(number, number, width)
        sheet.write_string(0, number, labels[key], header)
    sheet.set_row(0, 24)

    for row, (match, job) in enumerate(rows, start=1):
        mode = work_mode_of(job)
        cells = {
            "title": job.title,
            "company": job.company,
            "location": job.location or "",
            "mode": labels[mode] if mode else "",
            # "stale" and "low" are internal: to the user the job is still new.
            "status": labels.get(match.status, labels["new"]),
            "reasoning": match.reasoning or "",
            "matched": ", ".join(match.matched_skills),
            "missing": ", ".join(match.missing_skills),
            "red_flags": "\n".join(match.red_flags),
            "source": _SOURCE_NAMES.get(job.source, job.source.capitalize()),
        }
        # write_string never reads a cell as a formula, whatever a posting's text starts with.
        for key, value in cells.items():
            style = strong if key == "title" else text
            sheet.write_string(row, column[key], value[:_MAX_TEXT], style)
        score = round(match.score or 0)
        sheet.write_number(
            row, column["score"], score, next(style for floor, style in bands if score >= floor)
        )
        if job.posted_at:
            sheet.write_datetime(
                row, column["posted"], datetime.combine(job.posted_at.date(), time()), date
            )
        else:
            sheet.write_blank(row, column["posted"], None, date)
        if job.url.startswith(("https://", "http://")) and len(job.url) <= _MAX_URL:
            sheet.write_url(row, column["link"], job.url, link, string=labels["open"])
        else:
            sheet.write_string(row, column["link"], job.url[:_MAX_TEXT], text)
        sheet.set_row(row, _LINE_HEIGHT * _lines(cells))

    sheet.freeze_panes(1, 2)
    sheet.autofilter(0, 0, max(len(rows), 1), len(_COLUMNS) - 1)
    sheet.hide_gridlines(2)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    sheet.repeat_rows(0)
    book.close()
    return out.getvalue()


def _lines(cells: dict[str, str]) -> int:
    """How many lines the tallest cell wraps to: not every program fits row heights by itself."""
    widths = dict(_COLUMNS)
    tallest = max(
        sum(1 + len(line) // max(widths[key] - 2, 1) for line in value.split("\n"))
        for key, value in cells.items()
    )
    return min(max(tallest, 2), _MAX_LINES)
