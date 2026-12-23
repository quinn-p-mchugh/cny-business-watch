"""Store report PDFs under `archive/`, named by their update date."""

from __future__ import annotations

import functools
import hashlib
import io
import json
import re
import tempfile
from pathlib import Path

import pdfplumber

from cbw.parse import NotTheReportError, read_update_date

PDF_MAGIC = b"%PDF-"
MIN_PDF_BYTES = 20_000
"""Real reports are several hundred KB; anything tiny is a link or an error page."""


def sha256(data: bytes) -> str:
    """Hash bytes.

    Args:
        data: File contents.

    Returns:
        The hex SHA-256 digest.
    """
    return hashlib.sha256(data).hexdigest()


FINGERPRINTS_FILE = "fingerprints.json"
"""Cache in the archive folder: report id to its file and text hashes."""

_REISSUE = re.compile(r"^(.*?)(?:-(\d+))?$")


def report_sort_key(report_id: str) -> tuple[str, int]:
    """Sort key that puts same-day reissues after the original.

    Plain string order puts "2026-11-23-2" before "2026-11-23", because
    "-" sorts before ".pdf"'s ".". This key compares the date, then the
    reissue number.

    Args:
        report_id: An archive file stem.

    Returns:
        (date, reissue number), with 1 for the original.

    Raises:
        ValueError: If the id spans more than one line, which no file name does.

    Examples:
        >>> sorted(["2026-11-23-2", "2026-11-23", "2026-12-17"], key=report_sort_key)
        ['2026-11-23', '2026-11-23-2', '2026-12-17']
    """
    match = _REISSUE.match(report_id)
    if match is None:
        raise ValueError(f"Not a report id: {report_id!r}")
    date_part, number = match.group(1), match.group(2)
    if number and len(date_part) == len("2026-11-23"):
        return date_part, int(number)
    return report_id, 1


def archived_pdfs(archive_dir: Path) -> list[Path]:
    """List archived PDFs, oldest report first.

    Args:
        archive_dir: The archive folder.

    Returns:
        PDF paths in report order.
    """
    return sorted(archive_dir.glob("*.pdf"), key=lambda p: report_sort_key(p.stem))


def text_fingerprint(path: Path) -> str:
    """Hash a PDF's text, ignoring how the file itself is encoded.

    DOL's server can return different bytes for the same document, so
    files are compared by their text as well as their bytes.

    A file with the same bytes as one read before in the same process is
    not read again.

    Args:
        path: A PDF.

    Returns:
        The hex SHA-256 of the whitespace-normalized text of every page.
    """
    return text_fingerprint_of(path.read_bytes())


@functools.cache
def text_fingerprint_of(data: bytes) -> str:
    """Hash a PDF's text, given its bytes; `text_fingerprint` keeps the result.

    Args:
        data: The PDF.

    Returns:
        The hex SHA-256 of the whitespace-normalized text of every page.
    """
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = " ".join(page.extract_text() or "" for page in pdf.pages)
    return sha256(" ".join(text.split()).encode("utf-8"))


def fingerprints(archive_dir: Path) -> dict[str, dict[str, str]]:
    """Return file and text hashes for every archived PDF, updating the cache.

    Args:
        archive_dir: The archive folder.

    Returns:
        Report id to {"file": ..., "text": ...}.
    """
    cache_path = archive_dir / FINGERPRINTS_FILE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        cache = {}
    current: dict[str, dict[str, str]] = {}
    for pdf in archived_pdfs(archive_dir):
        file_hash = sha256(pdf.read_bytes())
        cached = cache.get(pdf.stem, {})
        text_hash = cached["text"] if cached.get("file") == file_hash else text_fingerprint(pdf)
        current[pdf.stem] = {"file": file_hash, "text": text_hash}
    if current != cache:
        cache_path.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return current


def check_pdf_bytes(data: bytes, source: str) -> None:
    """Reject data that cannot be a report PDF.

    Args:
        data: Downloaded or uploaded bytes.
        source: Where the bytes came from, for error messages.

    Raises:
        NotTheReportError: If the bytes are not a PDF or are too small.
    """
    if not data.startswith(PDF_MAGIC) or len(data) < MIN_PDF_BYTES:
        raise NotTheReportError(f"{source}: not a valid report PDF ({len(data)} bytes).")


def next_report_id(update_date: str, archive_dir: Path) -> str:
    """Choose a free archive name for a report.

    Same-day reissues with different bytes get "-2", "-3", and so on.

    Args:
        update_date: ISO update date, for example "2026-11-23".
        archive_dir: The archive folder.

    Returns:
        An id with no existing file in `archive_dir`.
    """
    report_id, n = update_date, 2
    while (archive_dir / f"{report_id}.pdf").exists():
        report_id, n = f"{update_date}-{n}", n + 1
    return report_id


def update_date_of(data: bytes) -> str:
    """Read the update date from PDF bytes.

    Args:
        data: PDF contents.

    Returns:
        The ISO update date.

    Raises:
        NotTheReportError: If the PDF is not the report or cannot be read.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "report.pdf"
        path.write_bytes(data)
        try:
            return read_update_date(path).isoformat()
        except NotTheReportError:
            raise
        except Exception as e:  # pdfplumber raises many types for damaged files
            raise NotTheReportError(f"PDF cannot be read: {e}") from e


def archive_pdf(data: bytes, source: str, archive_dir: Path) -> str | None:
    """Validate and store a PDF as `archive/<update-date>.pdf`.

    Args:
        data: PDF contents.
        source: Where the bytes came from, for messages.
        archive_dir: The archive folder; created if missing.

    Returns:
        The new report id, or None if the same file, or a file with the
        same text, is already archived.

    Raises:
        NotTheReportError: If the data is not the report.
    """
    check_pdf_bytes(data, source)
    archive_dir.mkdir(parents=True, exist_ok=True)
    known = fingerprints(archive_dir)
    update_date = update_date_of(data)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "new.pdf"
        path.write_bytes(data)
        hashes = {"file": sha256(data), "text": text_fingerprint(path)}
    for report_id, known_hashes in known.items():
        if known_hashes["file"] == hashes["file"] or known_hashes["text"] == hashes["text"]:
            print(f"{source}: same as archived report {report_id}; nothing new.")
            return None
    report_id = next_report_id(update_date, archive_dir)
    (archive_dir / f"{report_id}.pdf").write_bytes(data)
    fingerprints(archive_dir)
    print(f"{source}: archived as archive/{report_id}.pdf")
    return report_id
