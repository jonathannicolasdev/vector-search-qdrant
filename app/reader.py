"""Turn an uploaded file into short passages that can be searched."""
import re
import textwrap
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

PASSAGE_LENGTH = 500  # characters, comfortably within what the model can read at once


class UnreadableFile(Exception):
    """The message is shown to the person uploading."""


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|(?<=[。！？])|\n\s*\n", text)
    return [" ".join(p.split()) for p in parts if p and p.strip()]


def passages(text: str) -> list[str]:
    """Group whole sentences into passages. Very long sentences are cut."""
    result, current = [], ""
    for sentence in sentences(text):
        for piece in textwrap.wrap(sentence, PASSAGE_LENGTH):
            if current and len(current) + len(piece) + 1 > PASSAGE_LENGTH:
                result.append(current)
                current = piece
            else:
                current = f"{current} {piece}".strip()
    if current:
        result.append(current)
    return result


def read_pages(name: str, data: bytes) -> list[tuple[int | None, str]]:
    """Return (page number, text) pairs. Text files have no page numbers."""
    kind = Path(name).suffix.lower()
    if kind in {".txt", ".md"}:
        try:
            return [(None, data.decode("utf-8-sig"))]
        except UnicodeDecodeError:
            raise UnreadableFile("This file isn't plain text. Save it as UTF-8, then try again.")
    if kind == ".pdf":
        try:
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted and not reader.decrypt(""):
                raise UnreadableFile("This PDF needs a password. Remove the password, then try again.")
            return [(i, page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
        except UnreadableFile:
            raise
        except Exception:
            raise UnreadableFile("This PDF couldn't be read. It may be damaged.")
    raise UnreadableFile("Choose a PDF, .txt or .md file.")


def read_file(name: str, data: bytes) -> list[tuple[int | None, str]]:
    found = [(page, p) for page, text in read_pages(name, data) for p in passages(text)]
    if not found:
        raise UnreadableFile("No text found. Scanned pages are pictures, so they can't be searched.")
    return found
