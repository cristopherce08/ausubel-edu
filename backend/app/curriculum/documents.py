from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePath
import re
import unicodedata
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_UNPACKED = 50 * 1024 * 1024
MAX_TEXT = 400_000
PDF_ACTIONS = {"/JS", "/JavaScript", "/Launch", "/OpenAction", "/AA", "/EmbeddedFiles", "/XFA", "/RichMedia", "/EF"}


class DocumentError(Exception):
    """A stable error code suitable for the authorized processing view."""


@dataclass(frozen=True)
class FragmentText:
    reference: str
    content: str


def safe_file(filename: str, mime: str, content: bytes) -> tuple[str, str]:
    name = PurePath(filename.replace(chr(92), "/")).name
    suffix = PurePath(name).suffix.lower()
    name = "".join(char for char in name if char.isprintable())[-160:]
    if suffix not in MIME or mime not in {MIME[suffix], "application/octet-stream"}:
        raise DocumentError("unsupported_format")
    if suffix == ".pdf":
        if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
            raise DocumentError("invalid_signature")
        # Check the object graph once before the upload may be downloaded or queued.
        inspect_pdf(content)
    else:
        validate_package(content)
    return name, suffix


def validate_package(content: bytes) -> None:
    if not content.startswith(b"PK\x03\x04"):
        raise DocumentError("invalid_signature")
    try:
        with ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 1000 or sum(item.file_size for item in members) > MAX_UNPACKED:
                raise DocumentError("unpacked_size")
            names = {item.filename for item in members}
            if len(names) != len(members) or not {"[Content_Types].xml", "word/document.xml"} <= names:
                raise DocumentError("invalid_document")
            for item in members:
                key = item.filename.lower()
                if (
                    key.startswith("/") or ".." in key.split("/") or chr(92) in key or item.flag_bits & 1
                    or "vbaproject" in key or "activex" in key or "embeddings/" in key
                    or key.endswith((".exe", ".bin", ".bat", ".dll", ".js", ".ps1", ".cmd", ".msi", ".vbs"))
                ):
                    raise DocumentError("active_content")
            for member in names:
                if member.endswith((".xml", ".rels")):
                    xml = archive.read(member)
                    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)|macroEnabled|oleObject|altChunk|DDEAUTO|INCLUDETEXT", xml, re.I):
                        raise DocumentError("active_content")
            if archive.testzip() is not None:
                raise DocumentError("invalid_document")
            Document(BytesIO(content))
    except DocumentError:
        raise
    except Exception:
        raise DocumentError("invalid_document") from None


def inspect_pdf(content: bytes) -> PdfReader:
    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted or not 0 < len(reader.pages) <= 200:
            raise DocumentError("encrypted_or_page_limit")
        pending = [reader.trailer["/Root"]]
        seen: set[int] = set()
        while pending:
            value = pending.pop().get_object()
            if id(value) in seen:
                continue
            seen.add(id(value))
            if len(seen) > 50_000:
                raise DocumentError("document_complexity")
            if isinstance(value, dict):
                if PDF_ACTIONS.intersection(value) or str(value.get("/S")) in {"/JavaScript", "/Launch", "/SubmitForm", "/ImportData"}:
                    raise DocumentError("active_content")
                pending.extend(value.values())
            elif isinstance(value, list):
                pending.extend(value)
        return reader
    except DocumentError:
        raise
    except Exception:
        raise DocumentError("invalid_document") from None


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", "".join(char for char in text if char.isprintable() or char.isspace())).strip()


def records(content: bytes, suffix: str) -> list[dict[str, str]]:
    if suffix == ".pdf":
        reader = inspect_pdf(content)
        result = bounded_blocks((f"p. {number}", page.extract_text() or "") for number, page in enumerate(reader.pages, 1))
    else:
        document = Document(BytesIO(content))
        result = bounded_blocks(docx_blocks(document))
    if not result:
        raise DocumentError("requires_ocr" if suffix == ".pdf" else "empty_document")
    return result


def bounded_blocks(blocks: Iterator[tuple[str, str]]) -> list[dict[str, str]]:
    size = 0
    result = []
    for reference, text in blocks:
        for block in re.split(r"\n\s*\n", text):
            value = normalize(block)
            if value:
                size += len(value)
                if size > MAX_TEXT:
                    raise DocumentError("text_limit")
                result.append({"reference": reference, "text": value})
    return result


def docx_blocks(document) -> Iterator[tuple[str, str]]:
    for number, item in enumerate(document.iter_inner_content(), 1):
        if isinstance(item, Paragraph):
            yield f"bloque {number} · párrafo", item.text
        elif isinstance(item, Table):
            for row_number, row in enumerate(item.rows, 1):
                yield f"bloque {number} · tabla, fila {row_number}", " | ".join(cell.text for cell in row.cells)


def estimated_tokens(text: str) -> int:
    return max((len(text) + 3) // 4, int(len(text.split()) * 1.4))


def fragment_blocks(paragraphs: list[dict[str, str]], target: int, overlap: int) -> list[FragmentText]:
    parts: list[tuple[str, str]] = []
    for paragraph in paragraphs:
        # A very long block is split at word boundaries before packing.
        line: list[str] = []
        for word in paragraph["text"].split():
            for offset in range(0, len(word), target * 2):
                piece = word[offset:offset + target * 2]
                if line and estimated_tokens(" ".join([*line, piece])) > target - overlap:
                    parts.append((paragraph["reference"], " ".join(line)))
                    line = []
                line.append(piece)
        if line:
            parts.append((paragraph["reference"], " ".join(line)))

    fragments: list[FragmentText] = []
    current: list[tuple[str, str]] = []
    count = 0
    for reference, block in parts:
        tokens = estimated_tokens(block)
        if current and count + tokens > target:
            fragments.append(to_fragment(current))
            last_reference, last = current[-1]
            tail = last[-overlap * 4:].split(" ", 1)[-1] if overlap and len(last) > overlap * 4 else (last if overlap else "")
            current = [(last_reference, tail)] if tail else []
            count = estimated_tokens(tail)
        current.append((reference, block))
        count += tokens
    if current:
        fragments.append(to_fragment(current))
    return fragments


def to_fragment(blocks: list[tuple[str, str]]) -> FragmentText:
    start, end = blocks[0][0], blocks[-1][0]
    return FragmentText(start if start == end else f"{start} a {end}", "\n\n".join(text for _, text in blocks))
