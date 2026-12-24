import time

import pytest

from jobscout.pipeline import resume_file
from jobscout.pipeline.resume_file import (
    MAX_UPLOAD_BYTES,
    ResumeError,
    clean_resume,
    extract_text,
    remove_contacts,
)
from tests import resumes

FORMATS = {
    "cv.pdf": resumes.pdf,
    "cv.docx": resumes.docx,
    "cv.odt": resumes.odt,
    "cv.rtf": resumes.rtf,
    "cv.txt": lambda: resumes.TEXT.encode(),
    "cv.md": lambda: resumes.TEXT.encode("cp1252"),
}


@pytest.mark.parametrize("filename", FORMATS)
def test_every_format_gives_its_text(filename):
    text = extract_text(FORMATS[filename](), filename)
    for line in resumes.LINES:
        assert line in text


def test_the_content_decides_the_format_not_the_name():
    assert "Power BI" in extract_text(resumes.pdf(), "cv.docx")
    assert "Power BI" in extract_text(resumes.docx(), "cv")
    assert "Power BI" in extract_text(resumes.rtf(), "cv.doc")  # Word saves these too


def test_a_utf16_text_file_is_read():
    assert "Experiência" in extract_text(resumes.TEXT.encode("utf-16"), "cv.txt")


def test_word_tables_tabs_and_text_boxes_are_read_once():
    def p(inner: str) -> str:
        return f"<w:p><w:r>{inner}</w:r></w:p>"

    box = p("<w:t>Caixa lateral</w:t>")
    body = (
        p(f"<w:t>{'Python e SQL. ' * 20}</w:t>")
        + f"<w:tbl><w:tr><w:tc>{p('<w:t>Docker</w:t>')}</w:tc>"
        + f"<w:tc>{p('<w:t>Git</w:t><w:tab/><w:t>Linux</w:t>')}</w:tc></w:tr></w:tbl>"
        + p(
            f"<mc:AlternateContent><mc:Choice>{box}</mc:Choice>"
            f"<mc:Fallback>{box}</mc:Fallback></mc:AlternateContent>"
        )
    )
    text = extract_text(resumes.docx(body), "cv.docx")
    assert "Docker" in text
    assert "Git Linux" in text
    assert text.count("Caixa lateral") == 1


@pytest.mark.parametrize(
    ("data", "filename", "code"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"x" * 300, "cv.png", "unsupported"),
        (b"\x00\x01" * 300, "cv.txt", "unsupported"),
        (resumes.zipped({"xl/workbook.xml": "<x/>"}), "cv.xlsx", "unsupported"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"x" * 300, "cv.doc", "old_doc"),
        (b"a" * (MAX_UPLOAD_BYTES + 1), "cv.txt", "too_large"),
        (resumes.pdf(password="secret"), "cv.pdf", "protected"),
        (resumes.pdf(lines=[]), "cv.pdf", "no_text"),
        (b"too short", "cv.txt", "no_text"),
        (b"", "cv.txt", "no_text"),
        (b"%PDF-1.7 broken", "cv.pdf", "unreadable"),
        (b"PK\x03\x04 broken", "cv.docx", "unreadable"),
        (resumes.zipped({"word/document.xml": "<w:document"}), "cv.docx", "unreadable"),
        (
            resumes.zipped({"word/document.xml": '<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>'}),
            "cv.docx",
            "unreadable",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else "file",
)
def test_what_cannot_be_read_says_why(data, filename, code):
    with pytest.raises(ResumeError) as caught:
        extract_text(data, filename)
    assert caught.value.code == code


def test_a_pdf_locked_only_against_editing_is_read():
    assert "Power BI" in extract_text(resumes.pdf(password=""), "cv.pdf")


def test_a_zip_that_expands_past_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(resume_file, "MAX_XML_BYTES", 1000)
    data = resumes.docx(f"<w:p><w:r><w:t>{'a' * 5000}</w:t></w:r></w:p>")
    with pytest.raises(ResumeError) as caught:
        extract_text(data, "cv.docx")
    assert caught.value.code == "too_large"


def test_text_a_database_refuses_is_dropped():
    lines = resumes.TEXT + "\nfim\x00\x07\ud800!"
    text = extract_text(
        lines.encode("utf-16-le", "surrogatepass").join([b"\xff\xfe", b""]), "a.txt"
    )
    assert "\x00" not in text
    text.encode("utf-8")
    assert "fim" in text


@pytest.mark.parametrize(
    "contact",
    [
        "ana.souza+vagas@mail.example.com.br",
        "(11) 98765-4321",
        "11 98765-4321",
        "11987654321",
        "+55 11 98765-4321",
        "+55 (11) 9 8765-4321",
        "98765-4321",
        "+351 912 345 678",
        "+1 (415) 555-0132",
        "(415) 555-0132",
        "123.456.789-09",
        "CPF: 12345678909",
        "RG: 12.345.678-9",
        "Data de nascimento: 03/04/1995",
        "Nascido em 3 de abril de 1995",
        "Date of birth: April 3, 1995",
        "CEP 80010-000",
        "80010-000",
        "https://www.linkedin.com/in/ana-souza-123/",
        "www.anasouza.dev",
        "linkedin.com/in/ana-souza",
        "github.com/anasouza",
        "anasouza.github.io",
        "anasouza.com.br",
        "LinkedIn: ana-souza",
        "Rua das Flores, 123, ap 45",
        "Av. Paulista, 1000",
        "Endereço: Vila Nova, casa 3",
        "221 Baker Street",
        "E-mail: ana@example.com | Tel: (11) 98765-4321",
        "\n\nEndereço: Vila Nova",
    ],
)
def test_contacts_are_removed_and_the_rest_of_the_text_stays(contact):
    cleaned = remove_contacts(f"Resumo profissional\nantes\n{contact}\ndepois com Python")
    assert [line for line in cleaned.split("\n") if line] == [
        "Resumo profissional",
        "antes",
        "depois com Python",
    ]


@pytest.mark.parametrize(
    "line",
    [
        "Analista - Lojas Aurora - 2019-2023",
        "2019 - 2023",
        "12 2019-2023",
        "03/2019 a 12/2023",
        "Python 3.12, C++, C#, ASP.NET e Node.js/Express",
        "Reduzi custos em R$ 1.200.000 com 10.000 usuários",
        "Address customer issues quickly",
        "Led 5 projects to drive growth",
        "Aumentei a receita em 35% em 2022",
        "ISO 27001, AWS SAA-C03",
        "Nascido digital, trabalho com CI/CD",
    ],
)
def test_what_is_not_a_contact_survives(line):
    assert remove_contacts(f"Resumo\n{line}") == f"Resumo\n{line}"


@pytest.mark.parametrize(
    "first",
    [
        "Joana Prado Teixeira",
        "JOANA PRADO TEIXEIRA",
        "Joana Prado Teixeira | Analista de Dados",
        "Nome: Joana Prado Teixeira",
        "Curriculum Vitae\nJoana Prado Teixeira",
        "joana@example.com\nJoana Prado Teixeira",
    ],
)
def test_the_name_at_the_top_is_removed_everywhere(first):
    text = remove_contacts(f"{first}\nPython e SQL\nAtenciosamente, Joana  Prado Teixeira")
    assert "joana" not in text.lower()
    assert "Python e SQL" in text


@pytest.mark.parametrize(
    "first",
    ["Desenvolvedor Python", "Data Analyst", "Resumo Profissional", "Engenheira de Dados", "SQL"],
)
def test_a_role_or_a_heading_at_the_top_is_not_a_name(first):
    assert remove_contacts(f"{first}\nPython") == f"{first}\nPython"


@pytest.mark.parametrize("filename", FORMATS)
def test_a_clean_resume_keeps_the_work_and_loses_the_person(filename):
    text = clean_resume(FORMATS[filename](), filename)
    assert not [c for c in resumes.CONTACTS if c.lower() in text.lower()]
    for kept in ("Power BI", "2019-2023", "scikit-learn", "Analista de Suporte"):
        assert kept in text


def test_a_clean_resume_is_capped():
    assert len(clean_resume(b"Python e SQL.\n" * 9000, "cv.txt")) <= 20_000


@pytest.mark.parametrize(
    "piece", ["a.b-", "a.", "a@", "1", "1 ", "11 ", "Rua ", "A ", "-", "1 Aa "]
)
def test_a_hostile_text_does_not_stall_the_removal(piece):
    started = time.perf_counter()
    remove_contacts((piece * 40_000)[:40_000])
    assert time.perf_counter() - started < 5  # it took minutes when patterns were unbounded


SIDEBAR = "Contato\n{contact}\nHabilidades\nPower BI\nMárcia Vilela Antunes\nAnalista em Dados"


@pytest.mark.parametrize(
    ("contact", "filename"),
    [
        ("marcia.vilela@example.com", "cv.pdf"),
        ("linkedin.com/in/marcia-vilela-ti", "cv.pdf"),
        ("mvilela@example.com", "cv.pdf"),
        ("(41) 99876-5432", "Curriculo_Marcia_2026.pdf"),
    ],
)
def test_a_name_below_a_side_column_is_found_by_the_contacts(contact, filename):
    text = remove_contacts(SIDEBAR.format(contact=contact), filename)
    assert text == "Contato\nHabilidades\nPower BI\nAnalista em Dados"


def test_a_line_that_only_resembles_the_file_name_or_the_handle_stays():
    text = "Resumo\nMercado Aurora\nPython Django\ngithub.com/pythondev"
    assert remove_contacts(text, "cv-python.pdf") == "Resumo\nMercado Aurora\nPython Django"
