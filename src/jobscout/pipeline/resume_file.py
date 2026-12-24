"""A résumé file, turned into text that is safe to send to a provider.

Pure: bytes in, text out, no network and no database. The file itself is never kept, and
nothing here logs its name or its content. Removing contacts is pattern matching: e-mails,
phones, documents and links are caught reliably, names and addresses only most of the time.
"""

import codecs
import io
import re
import unicodedata
import zipfile
from collections.abc import Iterator
from typing import Literal
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.errors import DependencyError
from striprtf.striprtf import rtf_to_text

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_XML_BYTES = 20 * 1024 * 1024
MAX_CHARS = 20_000
MIN_CHARS = 200  # less than this is what a scanned page gives
_MAX_PAGES = 30
_MAX_NAMES = 5
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

ResumeErrorCode = Literal[
    "unsupported", "old_doc", "too_large", "protected", "unreadable", "no_text"
]

_MESSAGES: dict[ResumeErrorCode, str] = {
    "unsupported": "This file type is not supported. Use PDF, .docx, .odt, .rtf, .txt or .md.",
    "old_doc": "This is an old Word file (.doc). Save it as .docx or PDF and try again.",
    "too_large": "The file is too large. The limit is 5 MB.",
    "protected": "The file is protected by a password. Save a copy without it.",
    "unreadable": "The file could not be read. It may be damaged.",
    "no_text": "No text was found in the file. If it is a scan, export the résumé as PDF from "
    "Word or Google Docs.",
}


class ResumeError(ValueError):
    """The file cannot be used; ``code`` says why, for the page to word it."""

    def __init__(self, code: ResumeErrorCode) -> None:
        super().__init__(_MESSAGES[code])
        self.code = code


# --- From the file to its text ----------------------------------------------------------


def _pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        # A file locked only against editing opens with an empty password.
        if reader.is_encrypted and not reader.decrypt(""):
            raise ResumeError("protected")
        return "\n".join(page.extract_text() for page in reader.pages[:_MAX_PAGES])
    except DependencyError as exc:  # an encryption that needs a library JobScout does not ship
        raise ResumeError("protected") from exc


def _local(tag: object) -> str:
    return tag.rpartition("}")[2] if isinstance(tag, str) else ""


_PARAGRAPHS = {"p", "h"}
_BREAKS = {"br": "\n", "cr": "\n", "line-break": "\n", "tab": " ", "s": " "}
# Word repeats a text box in mc:Fallback; the others are not part of what a reader sees.
_SKIPPED = {"Fallback", "annotation", "tracked-changes", "instrText", "delText", "pPr", "rPr"}


def _docx_pieces(node: ElementTree.Element) -> Iterator[str]:
    name = _local(node.tag)
    if name in _SKIPPED:
        return
    if name == "t":
        yield node.text or ""
    elif name in _BREAKS:
        yield _BREAKS[name]
    for child in node:
        yield from _docx_pieces(child)
    if name in _PARAGRAPHS:
        yield "\n"


def _odt_pieces(node: ElementTree.Element) -> Iterator[str]:
    name = _local(node.tag)
    if name in _SKIPPED:
        return
    if name in _BREAKS:
        yield _BREAKS[name]
    yield node.text or ""
    for child in node:
        yield from _odt_pieces(child)
        yield child.tail or ""
    if name in _PARAGRAPHS:
        yield "\n"


def _zipped_xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    # The declared size can lie, so the read itself is bounded too.
    if archive.getinfo(name).file_size > MAX_XML_BYTES:
        raise ResumeError("too_large")
    with archive.open(name) as member:
        xml = member.read(MAX_XML_BYTES + 1)
    if len(xml) > MAX_XML_BYTES:
        raise ResumeError("too_large")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:  # no word processor writes one here
        raise ResumeError("unreadable")
    return ElementTree.fromstring(xml)


def _zip(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = set(archive.namelist())
        if "word/document.xml" in names:
            return "".join(_docx_pieces(_zipped_xml(archive, "word/document.xml")))
        if "content.xml" in names and "mimetype" in names:
            if b"opendocument.text" not in archive.read("mimetype")[:200]:
                raise ResumeError("unsupported")
            return "".join(_odt_pieces(_zipped_xml(archive, "content.xml")))
    raise ResumeError("unsupported")


def _plain(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", "ignore")
    if b"\x00" in data:
        raise ResumeError("unsupported")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _tidy(text: str) -> str:
    """Even spacing, and none of the characters a database or a JSON encoder refuses."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(
        ch if ch == "\n" or unicodedata.category(ch) not in ("Cc", "Cs", "Cf") else " "
        for ch in text
    )
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def extract_text(data: bytes, filename: str) -> str:
    """The file's text. The content decides the format; only plain text goes by extension."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ResumeError("too_large")
    try:
        if data.startswith(b"%PDF"):
            text = _pdf(data)
        elif data.startswith(b"PK\x03\x04"):
            text = _zip(data)
        elif data.startswith(b"{\\rtf"):
            text = str(rtf_to_text(data.decode("latin-1"), errors="ignore"))  # type: ignore[no-untyped-call]
        elif data.startswith(_OLE):
            raise ResumeError("old_doc")
        elif filename.lower().endswith((".txt", ".md")):
            text = _plain(data)
        else:
            raise ResumeError("unsupported")
    except ResumeError:
        raise
    except Exception as exc:  # the parsers raise many types on a damaged file
        raise ResumeError("unreadable") from exc
    text = _tidy(text)
    if len(text) < MIN_CHARS:
        raise ResumeError("no_text")
    return text


# --- Contact details --------------------------------------------------------------------

_MONTH_DATE = (
    r"(?:\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}"
    r"|\d{1,2}º?[ \t]+(?:de[ \t]+)?[^\W\d]{3,12}\.?,?[ \t]+(?:de[ \t]+)?\d{4}"
    r"|[^\W\d]{3,12}\.?[ \t]+\d{1,2},?[ \t]+\d{4})"
)
_TLD_WITH_PATH = r"(?:com|com\.br|io|dev|me|app|page|br|org|co|ai|link)"
_REST = r"[^\n|•]{0,120}"

# No pattern crosses a line break: ``_kept`` pairs the lines before and after by position.
# Runs start once (lookbehinds) and are bounded, so a hostile file cannot stall the server.
_CONTACTS = [
    # A labelled address takes its whole line.
    re.compile(
        r"(?im)^[^\w\n]*(?:endere[cç]o|address|resid[eê]ncia|morada|direcci[oó]n)\s*[:–].*$"
    ),
    # A street with a number: "Rua das Flores, 123, ap 45".
    re.compile(
        r"(?i)\b(?:rua|avenida|av\.?|travessa|alameda|rodovia|estrada|pra[cç]a)[ \t]+"
        r"[^\n|•\d]{2,60}\d" + _REST
    ),
    re.compile(
        r"\b\d{1,5} (?:[A-Z][\w.']* ){1,3}"
        r"(?:Street|St|Avenue|Ave|Road|Rd|Lane|Drive|Blvd|Boulevard)\b\.?" + _REST
    ),
    re.compile(r"(?<![\w.+\-])[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"),
    re.compile(r"(?i)\b(?:https?://|www\.)\S+"),
    re.compile(r"(?i)(?<![\w.\-])(?:[\w\-]{1,63}\.){1,6}" + _TLD_WITH_PATH + r"/\S*"),
    re.compile(r"(?i)\b[\w\-]+\.(?:github|gitlab|vercel|netlify)\.(?:io|app)\b"),
    re.compile(r"(?i)(?<![\w.\-])(?:[\w\-]{1,63}\.){1,6}(?:com\.br|com|dev|me|page)\b"),
    re.compile(
        r"(?i)\b(?:linkedin|github|gitlab|skype|telegram|instagram)[ \t]*:[ \t]*@?[\w.\-/]+"
    ),
    re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
    re.compile(r"(?i)\bCPF\b[ \t:nº.]*\d{11}\b"),
    re.compile(r"(?i)\bRG\b[ \t:nº.]*\d[\dxX.\-]{4,}"),
    re.compile(
        r"(?i)\b(?:data de nascimento|nascimento|nascid[oa]|date of birth|birth ?date|born|dob)"
        r"\b[ \t]*(?:em|on|in)?[ \t:]*" + _MONTH_DATE
    ),
    re.compile(r"(?i)\bCEP\b[ \t:]*\d{5}-?\d{3}\b"),
    re.compile(r"\b\d{5}-\d{3}\b"),
]

_PHONES = [
    re.compile(
        r"(?i)\b(?:telefone|tel|fone|celular|cel|whatsapp|phone|mobile)\b\.?[ \t]*:?[ \t]*"
        r"[+(\d][\d ().\-]{6,20}\d"
    ),
    re.compile(r"(?<![\w.])\+\d[\d ().\-]{6,18}\d(?!\w)"),
    re.compile(r"(?<![\w.])\(?0?\d{2}\)?[ .\-]?9?[ .\-]?\d{4}[ .\-]?\d{4}(?!\w)"),
    re.compile(r"(?<![\w.])\(?\d{3}\)?[ .\-]\d{3}[ .\-]\d{4}(?!\w)"),
    re.compile(r"(?<![\w.])9?\d{4}-\d{4}(?!\w)"),
]
_YEAR_RANGE = re.compile(r"(?:19|20)\d{2}[ .\-]?(?:19|20)\d{2}$")


def _phone(match: re.Match[str]) -> str:
    """Drop a phone; keep "2019-2023", which has the same shape as a short one."""
    return match.group() if _YEAR_RANGE.search(match.group()) else ""


# What is left of a line that held only contacts: "E-mail: | Telefone:".
_LABELS = re.compile(
    r"(?i)\b(?:e-?mail|telefones?|tel|fone|celular|cel|whatsapp|phone|mobile|contatos?|contact|"
    r"linkedin|github|gitlab|portf[oó]lio|site|website|blog|cep|cpf|rg)\b"
)

_NAME_LABEL = re.compile(r"(?i)^(?:nome(?: completo)?|name|full name)\s*:\s*")
_PARTICLES = {"da", "de", "do", "das", "dos", "e", "di", "del", "la", "van", "von"}
# Words that open a résumé without being anyone's name.
_NOT_A_NAME = re.compile(
    r"(?i)\b(?:curr[ií]cul|r[eé]sum|cv\b|perfil|profile|objetiv|objective|summary|sobre|about|"
    r"experi|educa|forma[cç]|habilid|skill|compet|projet|project|contat|contact|dados|data\b|"
    r"informa|desenvolv|develop|program|engenh|engineer|analist|analyst|cientist|scientist|"
    r"design|gerente|manager|consult|arquitet|architect|t[eé]cnic|technic|tech|estagi|intern\b|"
    r"j[uú]nior|pleno|s[eê]nior|lead|l[ií]der|suporte|support|software|full|front|back|web|"
    r"mobile|devops|cloud|product|produto|especialista|specialist|assistente|assistant|"
    r"auxiliar|professor|teacher|estudante|student|python|java|sql)"
)


def _name_in(line: str) -> str | None:
    """The part of ``line`` that looks like a person's name, if any."""
    candidate = _NAME_LABEL.sub("", re.split(r"[|•,–—]| - ", line)[0].strip()).strip()
    words = candidate.split()
    if (
        2 <= len(words) <= 5
        and not _NOT_A_NAME.search(candidate)
        and all(re.fullmatch(r"[^\W\d_][^\W\d_'’.\-]*(?:[\-'’][^\W\d_]+)*\.?", w) for w in words)
        and all(w[0].isupper() or w.lower() in _PARTICLES for w in words)
    ):
        return candidate
    return None


def _top_name(lines: list[str]) -> str | None:
    """The name in the first line, or right below a "Curriculum Vitae"."""
    for line in lines[:3]:
        name = _name_in(line)
        if name is not None:
            return name
        if not re.search(r"(?i)\b(?:curr[ií]cul|r[eé]sum[eé]|cv\b)", line):
            return None
    return None


def _plain_letters(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


# What usually spells the person's name: the e-mail's user and the profile's address.
_HANDLES = re.compile(
    r"(?i)(?<![\w.+\-])([\w.+\-]+)@|\b(?:linkedin\.com/in|github\.com|gitlab\.com)/([\w.\-%]+)"
)


def _names(original: str, cleaned: list[str], filename: str) -> list[str]:
    """The names to remove. In a two-column page the name may come after the side column, so
    any line that looks like one counts when the contacts or the file name spell part of it."""
    lines = [line for line in cleaned if line.strip()]
    top = _top_name(lines)
    clues = [filename, *(user or handle for user, handle in _HANDLES.findall(original))]
    spelled = _plain_letters(" ".join(clues))
    names = [top] if top is not None else []
    for line in lines:
        name = _name_in(line)
        if name is not None and any(
            len(word) >= 4 and word in spelled for word in _plain_letters(name).split()
        ):
            names.append(name)
    return list(dict.fromkeys(names))[:_MAX_NAMES]


def remove_contacts(text: str, filename: str = "") -> str:
    """``text`` without the contact details and the name that could be recognised."""
    cleaned = text
    for pattern in _CONTACTS:
        cleaned = pattern.sub("", cleaned)
    for pattern in _PHONES:
        cleaned = pattern.sub(_phone, cleaned)
    for name in _names(text, _kept(text, cleaned), filename):
        spelled = r"[ \t]+".join(re.escape(word) for word in name.split())
        cleaned = re.sub(
            rf"(?i)(?:\b(?:nome|name)[ \t]*:[ \t]*)?(?<!\w){spelled}(?!\w)", "", cleaned
        )
    return "\n".join(_kept(text, cleaned))


def _kept(before: str, after: str) -> list[str]:
    """``after``'s lines, without those the removal left empty or with labels only."""
    lines: list[str] = []
    for old, new in zip(before.split("\n"), after.split("\n"), strict=False):
        if old == new:
            lines.append(new)
            continue
        if re.search(r"[^\W_]", _LABELS.sub("", new)):
            lines.append(" ".join(new.split()).strip(" |•,;–-"))
    return lines


def clean_resume(data: bytes, filename: str) -> str:
    """The text of a résumé file, without contacts, at most ``MAX_CHARS`` long."""
    return remove_contacts(extract_text(data, filename)[: MAX_CHARS * 2], filename)[:MAX_CHARS]
