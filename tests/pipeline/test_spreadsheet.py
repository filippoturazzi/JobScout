import io
from datetime import datetime

from openpyxl import load_workbook

from jobscout.models import Job, Match
from jobscout.pipeline.spreadsheet import search_workbook


def _row(score=92.4, **job):
    fields = {
        "source": "linkedin",
        "external_id": "1",
        "title": "Engenheiro de IA",
        "company": "Ártemis",
        "location": "São Paulo, SP",
        "remote": True,
        "description": "d",
        "url": "https://example.com/1",
        "content_hash": "h",
        "posted_at": datetime(2026, 12, 20, 15, 30),
    } | job
    match = Match(
        job_id=1,
        user_id=1,
        search_id=1,
        similarity=0.5,
        score=score,
        status="saved",
        reasoning="Combina com Python.",
        matched_skills=["Python", "SQL"],
        missing_skills=["Go"],
        red_flags=["Inglês", "Plantão"],
    )
    return match, Job(**fields)


def _sheet(rows, locale="pt-BR"):
    return load_workbook(io.BytesIO(search_workbook(rows, locale))).active


def _cells(sheet, row=2):
    return {head.value: cell for head, cell in zip(sheet[1], sheet[row], strict=True)}


def test_each_field_has_its_own_column_in_the_users_language():
    cells = _cells(_sheet([_row()]))
    values = {name: cell.value for name, cell in cells.items()}
    assert values == {
        "Nota": 92,
        "Vaga": "Engenheiro de IA",
        "Empresa": "Ártemis",
        "Local": "São Paulo, SP",
        "Modelo": "Remoto",
        "Status": "Salva",
        "Publicada": datetime(2026, 12, 20),
        "Por que essa nota": "Combina com Python.",
        "Habilidades que você tem": "Python, SQL",
        "Habilidades que faltam": "Go",
        "Atenção": "Inglês\nPlantão",
        "Fonte": "LinkedIn",
        "Link": "Abrir vaga",
    }
    assert cells["Link"].hyperlink.target == "https://example.com/1"
    english = _cells(_sheet([_row()], "en"))
    assert (english["Status"].value, english["Work mode"].value) == ("Saved", "Remote")


def test_the_sheet_is_ready_to_read():
    sheet = _sheet([_row(), _row(score=30)])
    assert sheet.freeze_panes == "C2"
    assert sheet.auto_filter.ref == "A1:M3"
    assert sheet.column_dimensions["H"].width > 50
    assert sheet["H2"].alignment.wrap_text
    assert sheet["A2"].fill.fgColor.rgb != sheet["A3"].fill.fgColor.rgb


def test_a_postings_text_never_becomes_a_formula_or_an_odd_link():
    cells = _cells(_sheet([_row(company="=HYPERLINK(evil)", url="javascript:alert(1)")]))
    assert (cells["Empresa"].data_type, cells["Empresa"].value) == ("s", "=HYPERLINK(evil)")
    assert cells["Link"].hyperlink is None


def test_missing_fields_and_internal_statuses():
    match, job = _row(location=None, remote=False, posted_at=None)
    match.status, match.reasoning, match.red_flags = "stale", None, []
    cells = _cells(_sheet([(match, job)]))
    assert cells["Status"].value == "Nova"
    assert cells["Publicada"].value is None and not cells["Local"].value


def test_a_search_with_no_scored_job_still_opens():
    assert _sheet([]).max_row == 1
