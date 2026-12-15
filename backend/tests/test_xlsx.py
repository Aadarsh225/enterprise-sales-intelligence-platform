"""The .xlsx reader (Day 32): values, layout and defences against hostile files."""
import io
import zipfile

import pytest

from app.services import xlsx
from tests.xlsx_factory import MAIN, Raw, build


def test_reads_strings_numbers_and_booleans():
    content = build([["product_code", "name", "unit_price", "quantity_on_hand", "is_active"], ["P-1", "Widget", 19.99, 10, True]])

    assert xlsx.read_rows(content) == [
        (1, ["product_code", "name", "unit_price", "quantity_on_hand", "is_active"]),
        (2, ["P-1", "Widget", "19.99", "10", "true"]),
    ]


@pytest.mark.parametrize(
    "stored, expected",
    [
        ("19.989999999999998", "19.99"),  # binary noise beyond Excel's 15 digits
        ("0.30000000000000004", "0.3"),
        ("10", "10"),
        ("1.5E+2", "150"),
        ("9876543210", "9876543210"),
        ("2.5E-3", "0.0025"),
        ("-4", "-4"),
    ],
)
def test_numbers_are_written_as_excel_shows_them(stored, expected):
    content = build([["value"], [Raw("", f"<v>{stored}</v>")]])

    assert xlsx.read_rows(content)[1][1] == [expected]


def test_inline_strings_formulas_and_errors():
    content = build(
        [
            ["a", "b", "c"],
            [Raw('t="inlineStr"', "<is><t>inline</t></is>"), Raw("", "<f>1+1</f><v>2</v>"), Raw('t="str"', "<f>A1</f><v>text result</v>")],
            [Raw('t="e"', "<v>#N/A</v>"), Raw("", "<f>A1</f>"), None],
        ]
    )

    rows = xlsx.read_rows(content)
    assert rows[1] == (2, ["inline", "2", "text result"])
    assert rows[2] == (3, ["#N/A", ""])


def test_rich_text_shared_strings_are_joined():
    rich = (
        f'<?xml version="1.0"?><sst xmlns="{MAIN}"><si><r><t>Bold</t></r><r><t xml:space="preserve"> part</t></r>'
        "<rPh><t>ignored</t></rPh></si></sst>"
    ).encode()
    content = build([[Raw('t="s"', "<v>0</v>")]], extra_parts={"xl/sharedStrings.xml": rich})

    assert xlsx.read_rows(content) == [(1, ["Bold part"])]


def test_gaps_are_kept_as_empty_cells_and_missing_rows_skipped():
    content = build([["a", None, "c"], [], [None, "x"]], first_row=3)

    assert xlsx.read_rows(content) == [(3, ["a", "", "c"]), (4, []), (5, ["", "x"])]


def test_absolute_sheet_targets_are_followed():
    content = build([["a"]], sheet_target="/xl/worksheets/sheet1.xml")

    assert xlsx.read_rows(content) == [(1, ["a"])]


def test_strict_ooxml_namespaces_are_understood():
    content = build([["a", 1]])
    strict = "http://purl.oclc.org/ooxml/spreadsheetml/main"
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(buffer, "w") as target:
        for info in source.infolist():
            data = source.read(info).replace(MAIN.encode(), strict.encode())
            data = data.replace(
                b"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" ",
                b"http://purl.oclc.org/ooxml/officeDocument/relationships\" ",
            ).replace(b'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"', b'xmlns:r="http://purl.oclc.org/ooxml/officeDocument/relationships"')
            target.writestr(info, data)

    assert xlsx.read_rows(buffer.getvalue()) == [(1, ["a", "1"])]


@pytest.mark.parametrize(
    "content, message",
    [
        (b"product_code,name\nP-1,Widget\n", "not an Excel .xlsx workbook"),
        (b"\xd0\xcf\x11\xe0" + b"\x00" * 100, "older .xls files are not supported"),
        (b"", "not an Excel .xlsx workbook"),
    ],
)
def test_non_workbooks_are_refused(content, message):
    with pytest.raises(xlsx.XlsxError, match=message):
        xlsx.read_rows(content)


def test_a_zip_that_is_not_a_workbook_is_refused():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<document/>")

    with pytest.raises(xlsx.XlsxError, match="not an Excel .xlsx workbook"):
        xlsx.read_rows(buffer.getvalue())


def test_entity_declarations_are_refused():
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]>'
        f'<sst xmlns="{MAIN}"><si><t>&lol2;</t></si></sst>'
    ).encode()
    content = build([[Raw('t="s"', "<v>0</v>")]], extra_parts={"xl/sharedStrings.xml": bomb})

    with pytest.raises(xlsx.XlsxError, match="not allowed"):
        xlsx.read_rows(content)


def test_zip_bombs_are_refused(monkeypatch):
    monkeypatch.setattr(xlsx, "MAX_PART_BYTES", 1000)
    monkeypatch.setattr(xlsx, "MAX_TOTAL_BYTES", 10_000_000)
    content = build([["x" * 5000]])  # compresses to almost nothing, expands past the limit

    with pytest.raises(xlsx.XlsxError, match="too large"):
        xlsx.read_rows(content)


def test_oversized_uploads_are_refused(monkeypatch):
    monkeypatch.setattr(xlsx, "MAX_FILE_BYTES", 100)

    with pytest.raises(xlsx.XlsxError, match="larger than"):
        xlsx.read_rows(build([["a"] * 50]))


def test_sheet_paths_outside_the_workbook_are_refused():
    content = build([["a"]], sheet_target="../../etc/passwd")

    with pytest.raises(xlsx.XlsxError, match="could not be found"):
        xlsx.read_rows(content)


def test_too_many_columns_are_refused():
    wide = build([["x"] * (xlsx.MAX_COLUMNS + 1)])

    with pytest.raises(xlsx.XlsxError, match="columns"):
        xlsx.read_rows(wide)


def test_missing_shared_string_is_refused():
    content = build([[Raw('t="s"', "<v>7</v>")]])

    with pytest.raises(xlsx.XlsxError, match="does not exist"):
        xlsx.read_rows(content)
