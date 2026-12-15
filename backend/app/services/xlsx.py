"""Read the first worksheet of an Excel .xlsx workbook as rows of text (Day 32).

An .xlsx file is a zip archive of XML parts (Office Open XML). Only the
standard library is used, and the reader is defensive about untrusted
uploads:
- the archive and every part it reads are size-limited, which guards against
  zip bombs;
- XML with a DOCTYPE is refused, since a genuine workbook never has one. This
  rules out entity tricks, and Python's expat does not fetch external entities
  anyway;
- only the parts needed for cell values are read. Macros, external links and
  embedded objects are ignored.

Values come back as text, as a CSV would give them:
- shared and inline strings as written;
- numbers in their shortest form, trimmed to Excel's 15 significant digits so
  19.99 stays "19.99";
- booleans as "true" / "false";
- formula cells as their last calculated value.

Dates come back as Excel serial numbers; none of the import templates have
date columns.
"""
import io
import posixpath
import zipfile
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PART_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_COLUMNS = 200

RELATIONSHIP = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
STRICT_RELATIONSHIP = "http://purl.oclc.org/ooxml/officeDocument/relationships"


class XlsxError(ValueError):
    """The upload is not a readable .xlsx workbook."""


def _local(tag: str) -> str:
    """Element name without its namespace (transitional and strict OOXML use different ones)."""
    return tag.rsplit("}", 1)[-1]


def _read(archive: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_PART_BYTES:
        raise XlsxError("The workbook is too large to read")
    with archive.open(info) as part:
        data = part.read(MAX_PART_BYTES + 1)
    if len(data) > MAX_PART_BYTES:
        raise XlsxError("The workbook is too large to read")
    return data


def _xml(data: bytes) -> ElementTree.Element:
    if b"<!DOCTYPE" in data[:4096].upper() or b"<!ENTITY" in data.upper():
        raise XlsxError("The workbook contains XML declarations that are not allowed")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise XlsxError(f"The workbook is damaged: {exc}") from exc


def _first_sheet_path(archive: zipfile.ZipFile) -> str:
    workbook = _read(archive, "xl/workbook.xml")
    rels = _read(archive, "xl/_rels/workbook.xml.rels")
    if workbook is None or rels is None:
        raise XlsxError("This is not an Excel .xlsx workbook")
    sheet = next((e for e in _xml(workbook).iter() if _local(e.tag) == "sheet"), None)
    if sheet is None:
        raise XlsxError("The workbook has no worksheets")
    rel_id = sheet.get(f"{{{RELATIONSHIP}}}id") or sheet.get(f"{{{STRICT_RELATIONSHIP}}}id")
    for rel in _xml(rels).iter():
        if _local(rel.tag) == "Relationship" and rel.get("Id") == rel_id:
            target = rel.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            if not path.startswith("xl/"):
                break
            return path
    raise XlsxError("The workbook's first worksheet could not be found")


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    data = _read(archive, "xl/sharedStrings.xml")
    if data is None:
        return []
    strings = []
    for item in _xml(data):
        if _local(item.tag) != "si":
            continue
        # Plain text is one <t>; rich text has a <t> per run. Phonetic hints (<rPh>) are skipped.
        parts = []
        for node in item.iter():
            if _local(node.tag) == "rPh":
                break
            if _local(node.tag) == "t":
                parts.append(node.text or "")
        strings.append("".join(parts))
    return strings


def _column_index(reference: str) -> int:
    index = 0
    for char in reference:
        if not char.isalpha():
            break
        index = index * 26 + ord(char.upper()) - 64
    return index - 1


def _number(text: str) -> str:
    try:
        value = Decimal(text)
    except InvalidOperation:
        return text
    if not value.is_finite():
        return text
    # Excel keeps 15 significant digits; the XML may hold binary noise beyond them.
    rounded = Decimal(format(value, ".15g"))
    if rounded == rounded.to_integral_value():
        return str(int(rounded))
    return format(rounded.normalize(), "f")


def _cell_value(cell: ElementTree.Element, shared: list[str]) -> str:
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        return "".join(node.text or "" for node in cell.iter() if _local(node.tag) == "t")
    value = next((node.text for node in cell if _local(node.tag) == "v"), None)
    if value is None:
        return ""
    if kind == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            raise XlsxError("The workbook refers to a text value that does not exist")
    if kind == "b":
        return "true" if value.strip() == "1" else "false"
    if kind in ("str", "e"):
        return value
    return _number(value)


def read_rows(content: bytes) -> list[tuple[int, list[str]]]:
    """The first worksheet as (spreadsheet row number, cell texts), skipping missing rows."""
    if len(content) > MAX_FILE_BYTES:
        raise XlsxError(f"The workbook is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except (zipfile.BadZipFile, ValueError):
        raise XlsxError("This is not an Excel .xlsx workbook (older .xls files are not supported; save as .xlsx)")
    with archive:
        if sum(info.file_size for info in archive.infolist()) > MAX_TOTAL_BYTES:
            raise XlsxError("The workbook is too large to read")
        shared = _shared_strings(archive)
        sheet = _read(archive, _first_sheet_path(archive))
        if sheet is None:
            raise XlsxError("The workbook's first worksheet could not be found")
        rows = []
        for row in _xml(sheet).iter():
            if _local(row.tag) != "row":
                continue
            try:
                number = int(row.get("r") or (rows[-1][0] + 1 if rows else 1))
            except ValueError:
                raise XlsxError("The workbook has an invalid row number")
            cells: list[str] = []
            for position, cell in enumerate(c for c in row if _local(c.tag) == "c"):
                reference = cell.get("r")
                index = _column_index(reference) if reference else position
                if index < 0 or index >= MAX_COLUMNS:
                    raise XlsxError(f"The worksheet has more than {MAX_COLUMNS} columns")
                while len(cells) <= index:
                    cells.append("")
                cells[index] = _cell_value(cell, shared)
            rows.append((number, cells))
        return rows
