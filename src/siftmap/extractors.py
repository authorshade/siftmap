"""Plain text out of the file types people keep in their document folders."""

import json
import logging
import re
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from pypdf import PdfReader

MAX_CHARS = 60_000
MAX_PLAIN_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_BYTES = 200 * 1024 * 1024
MAX_XML_BYTES = 40 * 1024 * 1024
PDF_SECONDS = 15

DOCUMENTS = {".pdf", ".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods", ".rtf"}
PLAIN = {
    ".txt", ".md", ".rst", ".log", ".csv", ".tsv", ".tex", ".srt",
    ".html", ".htm", ".xml", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
}  # fmt: skip
CODE = {
    ".py", ".ipynb", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".c", ".h", ".cpp",
    ".hpp", ".cs", ".go", ".rs", ".rb", ".php", ".swift", ".m", ".r", ".lua", ".pl",
    ".sh", ".ps1", ".bat", ".sql", ".css", ".scss", ".vue", ".dart", ".scala",
}  # fmt: skip
IMAGES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif"}

logging.getLogger("pypdf").setLevel(logging.CRITICAL)


def kind_of(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGES:
        return "image"
    if suffix in CODE:
        return "code"
    if suffix in DOCUMENTS or suffix in PLAIN:
        return "document"
    return "other"


def extract_text(path: Path, size: int) -> str:
    """Return up to MAX_CHARS of text. Raises whatever the parser raises on broken files."""
    suffix = path.suffix.lower()
    if suffix in DOCUMENTS and size > MAX_DOCUMENT_BYTES:
        return ""
    if suffix == ".pdf":
        text = _pdf(path)
    elif suffix == ".docx":
        text = _zipped_xml(path, r"word/(document|footnotes)\.xml")
    elif suffix == ".pptx":
        text = _zipped_xml(path, r"ppt/slides/slide\d+\.xml")
    elif suffix == ".xlsx":
        text = _zipped_xml(path, r"xl/sharedStrings\.xml")
    elif suffix in {".odt", ".odp", ".ods"}:
        text = _zipped_xml(path, r"content\.xml")
    elif suffix == ".rtf":
        text = _rtf(_read_plain(path))
    elif suffix == ".ipynb":
        text = _notebook(path)
    elif suffix in {".html", ".htm"}:
        text = _html(_read_plain(path))
    else:
        text = _read_plain(path)
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


def _read_plain(path: Path) -> str:
    with open(path, "rb") as handle:
        raw = handle.read(MAX_PLAIN_BYTES)
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="ignore")
    if b"\0" in raw[:4096]:
        return ""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        # The read limit can cut the last character in half.
        if len(raw) == MAX_PLAIN_BYTES and exc.start > len(raw) - 4:
            return raw[: exc.start].decode("utf-8-sig")
        # cp1254 is cp1252 with the six Turkish letters swapped in.
        return raw.decode("cp1254", errors="replace")


def _pdf(path: Path) -> str:
    deadline = time.monotonic() + PDF_SECONDS
    parts: list[str] = []
    total = 0
    with open(path, "rb") as handle:
        reader = PdfReader(handle)
        if reader.is_encrypted and not reader.decrypt(""):
            return ""
        for page in reader.pages:
            text = page.extract_text() or ""
            parts.append(text)
            total += len(text)
            if total >= MAX_CHARS or time.monotonic() > deadline:
                break
    return "\n".join(parts)


def _zipped_xml(path: Path, pattern: str) -> str:
    parts: list[str] = []
    total = 0
    budget = MAX_XML_BYTES
    with zipfile.ZipFile(path) as archive:
        members = [m for m in archive.infolist() if re.fullmatch(pattern, m.filename)]
        members.sort(key=lambda m: (len(m.filename), m.filename))
        for member in members:
            # file_size is what the archive claims, so the read below is capped as well
            if member.file_size > budget:
                break
            with archive.open(member) as handle:
                data = handle.read(budget + 1)
            budget -= len(data)
            if budget < 0:
                break
            for element in ElementTree.fromstring(data).iter():
                tag = element.tag.rsplit("}", 1)[-1]
                if tag in {"p", "br", "tab", "si", "h"}:
                    parts.append(" ")
                for piece in (element.text, element.tail):
                    if piece and piece.strip():
                        parts.append(piece)
                        total += len(piece)
                if total >= MAX_CHARS:
                    return "".join(parts)
    return "".join(parts)


def _notebook(path: Path) -> str:
    # Only the cells: saved outputs are mostly base64 images.
    if path.stat().st_size > MAX_XML_BYTES:
        return ""
    cells = json.loads(path.read_text("utf-8")).get("cells", [])
    return "\n".join("".join(cell.get("source", "")) for cell in cells)


def _html(source: str) -> str:
    source = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", source)
    return re.sub(r"(?s)<[^>]{0,2000}>", " ", source)


def _rtf(source: str) -> str:
    source = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: _cp1254(m[1]), source)
    source = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m[1]) % 65536), source)
    header = r"\{\\(?:\*|fonttbl|colortbl|stylesheet|info)[^{}]*(?:\{[^{}]*\}[^{}]*)*\}"
    source = re.sub(header, " ", source)
    source = re.sub(r"\\[a-zA-Z]+-?\d* ?", " ", source)
    return re.sub(r"[{}\\]", " ", source)


def _cp1254(code: str) -> str:
    return bytes([int(code, 16)]).decode("cp1254", errors="ignore")
