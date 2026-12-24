"""One invented résumé, in every format the page accepts. Nobody here exists."""

import io
import zipfile
from xml.sax.saxutils import escape

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

LINES = [
    "Joana Prado Teixeira",
    "Rua das Laranjeiras, 120, ap 42 - Curitiba - PR",
    "joana.teixeira@example.com | (41) 99876-5432 | linkedin.com/in/joanaprado",
    "Resumo",
    "Analista de suporte com 4 anos de experiência, estudando análise de dados.",
    "Experiência",
    "Analista de Suporte - Lojas Aurora - 2019-2023",
    "Painéis em Power BI e consultas SQL para a equipe de vendas.",
    "Projetos",
    "Previsão de vendas com Python, pandas e scikit-learn.",
    "Formação",
    "Tecnólogo em Análise de Sistemas, 2018. Inglês intermediário.",
]
TEXT = "\n".join(LINES)
CONTACTS = ("Joana", "Teixeira", "example.com", "99876", "linkedin", "Laranjeiras")

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def zipped(files: dict[str, str | bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return out.getvalue()


def docx(body: str | None = None) -> bytes:
    if body is None:
        body = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>" for line in LINES)
    xml = f'<w:document xmlns:w="{W}" xmlns:mc="{MC}"><w:body>{body}</w:body></w:document>'
    return zipped({"[Content_Types].xml": "<Types/>", "word/document.xml": xml})


def odt() -> bytes:
    body = "".join(f"<text:p>{escape(line)}</text:p>" for line in LINES)
    ns = "urn:oasis:names:tc:opendocument:xmlns"
    return zipped(
        {
            "mimetype": "application/vnd.oasis.opendocument.text",
            "content.xml": f'<office:document-content xmlns:office="{ns}:office:1.0" '
            f'xmlns:text="{ns}:text:1.0"><office:body><office:text>{body}'
            "</office:text></office:body></office:document-content>",
        }
    )


def rtf() -> bytes:
    body = "\\par\n".join(
        "".join(ch if ord(ch) < 128 else f"\\'{ch.encode('cp1252').hex()}" for ch in line)
        for line in LINES
    )
    return ("{\\rtf1\\ansi\\ansicpg1252 " + body + "}").encode("ascii")


def pdf(lines: list[str] | None = None, password: str | None = None) -> bytes:
    """A one-page PDF; ``lines=[]`` gives what a scan gives, a page with no text."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    commands = [b"BT /F1 11 Tf 50 800 Td 16 TL"]
    for line in LINES if lines is None else lines:
        text = line.encode("cp1252").replace(b"(", b"\\(").replace(b")", b"\\)")
        commands.append(b"(" + text + b") Tj T*")
    stream = DecodedStreamObject()
    stream.set_data(b"\n".join([*commands, b"ET"]))
    page[NameObject("/Contents")] = writer._add_object(stream)
    if password is not None:
        writer.encrypt(password, algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
