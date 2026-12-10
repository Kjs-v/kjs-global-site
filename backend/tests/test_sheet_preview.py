"""Excel / CSV preview read on our server (services/sheet_preview.py, GET /files/{id}/sheet).

Normal files, the limits in config/storage.ini and their edges, and the things that must be refused.
"""

import io
import zipfile
from datetime import date, datetime, time, timedelta

import pytest
from openpyxl import Workbook

from app.core.config import ini
from app.core.errors import AppError
from app.services import file_check, sheet_preview
from tests.conftest import login, make_user
from tests.test_files import _upload

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(*sheets: tuple[str, list[list]], formats: dict[str, str] | None = None) -> bytes:
    """A real .xlsx made with openpyxl. formats: {"B2": "0.0%"} sets a cell's number format (first sheet)."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    for ref, fmt in (formats or {}).items():
        wb.worksheets[0][ref].number_format = fmt
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _limits(monkeypatch, **values) -> None:
    for key, value in values.items():
        monkeypatch.setenv(f"KJS__STORAGE__{key.upper()}", str(value))
    ini.reload_now()


def _read(name: str, data: bytes) -> list[dict]:
    return sheet_preview.read(name, data)["sheets"]


# ---------- Normal files ----------


def test_an_xlsx_with_two_sheets_comes_back_as_text_cells():
    data = _xlsx(("Prices", [["Item", "Qty"], ["Coffee", 12], ["Tea", 3.5]]), ("Notes", [["ok"]]))
    sheets = _read("prices.xlsx", data)
    assert [s["name"] for s in sheets] == ["Prices", "Notes"]
    assert sheets[0]["rows"] == [["Item", "Qty"], ["Coffee", "12"], ["Tea", "3.5"]]
    assert sheets[0]["cut"] is False and sheets[1]["rows"] == [["ok"]]


def test_common_number_formats_look_like_excel():
    rows = [
        ["pct", 0.125],
        ["money", 1234.5],
        ["plain", 9876543210.0],  # a phone typed as a number: no ".0"
        ["float", 0.1 + 0.2],  # no float noise (0.30000000000000004)
        ["whole", 1234567],
        ["day", date(2026, 11, 20)],
        ["stamp", datetime(2026, 11, 20, 14, 30)],
        ["clock", time(9, 5)],
        ["yes", True],
    ]
    data = _xlsx(("S", rows), formats={"B1": "0.0%", "B2": "#,##0.00", "B5": "#,##0", "B8": "h:mm"})
    got = {r[0]: r[1] for r in _read("f.xlsx", data)[0]["rows"]}
    assert got["pct"] == "12.5%"
    assert got["money"] == "1,234.50"
    assert got["plain"] == "9876543210"
    assert got["float"] == "0.3"
    assert got["whole"] == "1,234,567"
    assert got["day"] == "20-Nov-2026"
    assert got["stamp"] == "20-Nov-2026 14:30"
    assert got["clock"] == "09:05"
    assert got["yes"] == "TRUE"


def test_currency_and_odd_formats_show_the_plain_number():
    data = _xlsx(
        ("S", [[1234.5], [-42], [7]]),
        formats={"A1": '[$₹-4009]#,##0.00', "A2": "#,##0;[Red]-#,##0", "A3": '"pcs"'},
    )
    rows = _read("f.xlsx", data)[0]["rows"]
    assert rows == [["1,234.50"], ["-42"], ["7"]]  # symbol dropped, sign kept, a text-only format shows the value


def test_number_cell_helpers_directly():
    assert sheet_preview._cell(None) == ""
    assert sheet_preview._cell(timedelta(hours=27, minutes=5)) == "27:05"  # a [h]:mm duration
    assert sheet_preview._cell(timedelta(minutes=-1)) == "-0:01"
    assert sheet_preview._cell(timedelta(hours=1, seconds=30)) == "1:00:30"
    assert sheet_preview._cell(time(9, 5, 7)) == "09:05:07"
    assert sheet_preview._cell("  spaced  ") == "spaced"
    assert sheet_preview._cell("x" * 2000) == "x" * sheet_preview.MAX_CELL
    assert sheet_preview._number(0.5, "0%") == "50%"
    assert sheet_preview._number(2.0, "General") == "2"
    assert sheet_preview._number(2.0, "") == "2"


def test_rounding_and_formats_we_do_not_work_out():
    n = sheet_preview._number
    assert n(0.125, "0.00") == "0.13"  # half up, like Excel (Python alone gives 0.12)
    assert n(2.5, "0") == "3" and n(-2.5, "0") == "-3"
    assert n(0.0007, "0.0%") == "0.1%"
    # Scientific, fractions, scaled by thousands, hidden: the plain number, never a wrong-looking one
    assert n(1.23e-7, "0.00E+00") == "1.23e-07"
    assert n(0.5, "# ?/?") == "0.5"
    assert n(12345678, "#,##0,,") == "12345678"
    assert n(42, ";;;") == "42"
    assert n(1e300, "0.00") == "1e+300"  # too big to round: no crash
    assert n(1234, '"Rs."#,##0.00/-') == "1,234.00"  # the Indian "/-" ending is not a fraction


def test_a_formula_never_comes_back_as_its_formula():
    # A file saved by openpyxl keeps no computed value: the cell is empty, never "=A1*2"
    data = _xlsx(("S", [[2, "=A1*2"]]))
    assert _read("f.xlsx", data)[0]["rows"] == [["2"]]


def test_csv_keeps_rupee_and_hindi_and_cells_as_written():
    text = "नाम,कीमत,code\nचाय,₹120,1-2\n"
    sheets = _read("list.csv", "﻿".encode() + text.encode())  # Excel's "CSV UTF-8" adds a BOM
    assert sheets == [{"name": "Sheet1", "rows": [["नाम", "कीमत", "code"], ["चाय", "₹120", "1-2"]], "cut": False}]


def test_csv_from_windows_excel_and_semicolons():
    assert _read("w.csv", "Café;€5\n".encode("cp1252"))[0]["rows"] == [["Café", "€5"]]
    assert _read("t.csv", b"a\tb\n1\t2\n")[0]["rows"] == [["a", "b"], ["1", "2"]]


def test_empty_rows_inside_stay_and_trailing_ones_go():
    rows = _read("e.csv", b"a,b\n\nc,d\n\n\n")[0]["rows"]
    assert rows == [["a", "b"], [], ["c", "d"]]
    assert _read("x.csv", b"a,,,\n")[0]["rows"] == [["a"]]  # empty cells at a row's end are dropped


# ---------- Limits (config/storage.ini) and their edges ----------


def test_rows_past_the_limit_are_cut(monkeypatch):
    _limits(monkeypatch, preview_max_rows=50)
    exact = "".join(f"{i}\n" for i in range(50)).encode()
    assert _read("a.csv", exact)[0] == {"name": "Sheet1", "rows": [[str(i)] for i in range(50)], "cut": False}
    more = exact + b"50\n"
    s = _read("b.csv", more)[0]
    assert len(s["rows"]) == 50 and s["cut"] is True
    # Empty rows right after the limit don't hide that the sheet goes on
    gap = exact + b"\n" * 10 + b"late\n"
    assert _read("c.csv", gap)[0]["cut"] is True
    # Only empty rows after the limit: not cut
    assert _read("d.csv", exact + b"\n\n")[0]["cut"] is False


def test_rows_past_the_limit_are_cut_in_excel_too(monkeypatch):
    _limits(monkeypatch, preview_max_rows=50)
    s = _read("r.xlsx", _xlsx(("S", [[i] for i in range(80)])))[0]
    assert len(s["rows"]) == 50 and s["cut"] is True and s["rows"][-1] == ["49"]


def test_columns_past_the_limit_are_cut(monkeypatch):
    _limits(monkeypatch, preview_max_cols=5)
    s = _read("w.xlsx", _xlsx(("S", [list(range(7)), [1, 2]])))[0]
    assert s["rows"] == [["0", "1", "2", "3", "4"], ["1", "2"]] and s["cut"] is True
    assert _read("n.csv", b"1,2,3,4,5\n")[0]["cut"] is False  # exactly the limit: not cut


def test_a_cell_far_to_the_right_still_says_cut(monkeypatch):
    _limits(monkeypatch, preview_max_cols=5)
    row = [1] + [None] * 58 + ["far"]  # column 60, with columns 2 to 59 empty
    s = _read("far.xlsx", _xlsx(("S", [row])))[0]
    assert s["rows"] == [["1"]] and s["cut"] is True


def test_only_the_first_sheets_are_shown(monkeypatch):
    _limits(monkeypatch, preview_max_sheets=1)
    sheets = _read("s.xlsx", _xlsx(("One", [[1]]), ("Two", [[2]])))
    assert [s["name"] for s in sheets] == ["One"]


def test_a_file_over_the_size_limit_is_refused(monkeypatch):
    _limits(monkeypatch, preview_max_mb=1)
    with pytest.raises(AppError) as e:
        sheet_preview.read("big.csv", b"a,b\n" * 300_000)  # 1.2 MB
    assert e.value.status_code == 413 and e.value.code == "too_big"


def test_a_bad_limit_in_the_file_is_refused_and_the_defaults_stay(monkeypatch):
    before = ini.reload_now().storage.model_dump()
    for key, bad in (("preview_max_mb", 0), ("preview_max_rows", 6000), ("preview_max_cols", 1)):
        monkeypatch.setenv(f"KJS__STORAGE__{key.upper()}", str(bad))
        assert ini.reload_now().storage.model_dump() == before, key
        assert "storage" in ini.REFUSED
        monkeypatch.delenv(f"KJS__STORAGE__{key.upper()}")
    assert ini.reload_now().storage.preview_max_rows == 1000  # the default (config/storage.ini)


def test_an_excel_file_that_unzips_too_big_is_refused(monkeypatch):
    # A small upload can unzip to a lot, and openpyxl loads all of its texts first
    _limits(monkeypatch, preview_max_unzipped_mb=1)
    data = _xlsx(("S", [[f"text {i} " + "x" * 400] for i in range(4000)]))  # about 2 MB of texts
    assert len(data) < 1024 * 1024  # the file itself is small
    with pytest.raises(AppError) as e:
        sheet_preview.read("small.xlsx", data)
    assert e.value.status_code == 413 and e.value.code == "too_big"


def _with_part(data: bytes, name: str, body: bytes) -> bytes:
    """The same .xlsx with one part added or replaced."""
    src, out = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in src.infolist():
            if item.filename != name:
                z.writestr(item, src.read(item.filename))
        z.writestr(name, body)
    return out.getvalue()


def test_the_size_cap_counts_every_part_whatever_its_name(monkeypatch):
    # openpyxl finds parts by the file's own index, so a big part can have any name
    _limits(monkeypatch, preview_max_unzipped_mb=1)
    data = _with_part(_xlsx(("S", [["a"]])), "xl/anything/odd.bin", b"0" * (2 * 1024 * 1024))
    assert len(data) < 100_000
    with pytest.raises(AppError) as e:
        sheet_preview.read("named.xlsx", data)
    assert e.value.code == "too_big"


def test_a_row_with_more_cells_than_excel_allows_is_refused():
    # <c/> is about 4 bytes: a few MB of XML could hold millions of cells in one row
    base = _xlsx(("S", [["a"]]))
    row = b'<row r="1">' + b"<c/>" * 20_000 + b"</row>"
    sheet = (
        b'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        b"<sheetData>" + row + b"</sheetData></worksheet>"
    )
    with pytest.raises(AppError) as e:
        sheet_preview.read("wide.xlsx", _with_part(base, "xl/worksheets/sheet1.xml", sheet))
    assert e.value.status_code == 422 and e.value.code == "bad_file"
    # A namespaced sheet (x:row, x:c) is counted the same way
    ns = sheet.replace(b"<row", b"<x:row").replace(b"</row>", b"</x:row>").replace(b"<c/>", b"<x:c/>")
    assert sheet_preview._xlsx_safe(_with_part(base, "xl/worksheets/sheet1.xml", ns), 20) == "too_wide"
    assert sheet_preview._xlsx_safe(base, 20) == ""  # a normal file is fine


def test_a_csv_row_that_spans_many_lines_is_refused():
    # A quoted field can hold a line break, so one row can go on past any line-length check
    text = '"x\n",' + "b," * 20_000 + "\n"
    with pytest.raises(AppError) as e:
        sheet_preview.read("span.csv", text.encode())
    assert e.value.code == "bad_file"
    assert sheet_preview._widest_csv_row('a,"b,\nc",d\ne\n', ",", 10) == 3  # the comma in quotes is no field


def test_a_csv_with_one_huge_line_is_refused():
    with pytest.raises(AppError) as e:
        sheet_preview.read("wide.csv", b"ab," * 100_000)  # 300,000 characters on one line
    assert e.value.status_code == 422 and e.value.code == "bad_file"
    assert sheet_preview._longest_line("a\nbcd\nef") == 3


def test_only_a_few_previews_are_read_at_once(monkeypatch):
    _limits(monkeypatch, preview_at_once=1)
    with sheet_preview.slot():
        with pytest.raises(AppError) as e:
            with sheet_preview.slot():
                pass
        assert e.value.status_code == 503 and e.value.code == "busy"
    with sheet_preview.slot():  # free again afterwards
        pass


def test_type_and_size_are_checked_before_the_file_is_fetched(monkeypatch):
    _limits(monkeypatch, preview_max_mb=1)
    with pytest.raises(AppError) as e:
        sheet_preview.check("plan.xlsx", 2 * 1024 * 1024)
    assert e.value.code == "too_big"
    with pytest.raises(AppError) as e:
        sheet_preview.check("old.xls", 10)
    assert e.value.code == "file_type"
    sheet_preview.check("plan.xlsx", 10)  # fine: no error


# ---------- Things that must be refused ----------


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("old.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100, "file_type"),  # old Excel: Download
        ("spec.pdf", b"%PDF-1.4 %%EOF", "file_type"),
        ("noext", b"a,b", "file_type"),
        ("cut.xlsx", b"PK\x03\x04 half a file", "file_broken"),
        ("fake.xlsx", b"a,b\n1,2\n", "file_broken"),  # a CSV renamed to .xlsx
        ("bin.csv", b"a,b\x00\x01", "file_broken"),  # zero bytes: not text
        ("empty.csv", b"", "file_broken"),
    ],
)
def test_wrong_or_broken_files_are_refused(name, data, code):
    with pytest.raises(AppError) as e:
        sheet_preview.read(name, data)
    assert e.value.status_code == 422 and e.value.code == code


def test_a_zip_bomb_is_refused(monkeypatch):
    monkeypatch.setattr(file_check, "MAX_UNZIPPED", 50_000)  # a real bomb is 300 MB: same rule, smaller
    data = _xlsx(("S", [["x" * 100] for _ in range(1000)]))  # unzips to well over 50 KB
    with pytest.raises(AppError) as e:
        sheet_preview.read("bomb.xlsx", data)
    assert e.value.code == "file_broken"


def test_a_zip_with_an_excel_folder_but_no_workbook_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/nothing.txt", "hi")
    with pytest.raises(AppError) as e:
        sheet_preview.read("odd.xlsx", buf.getvalue())
    assert e.value.status_code == 422 and e.value.code == "bad_file"


# ---------- The API: who may read it ----------


async def test_the_sheet_api_for_allowed_staff_only(client):
    await make_user("cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    await login(client, "cat@kjsindia.com")
    xlsx = (await _upload(client, file=("plan.xlsx", _xlsx(("Plan", [["a", 1]])), XLSX_TYPE))).json()["id"]
    csv = (await _upload(client, file=("p.csv", "चाय,₹5\n".encode(), "text/csv"))).json()["id"]
    pdf = (await _upload(client)).json()["id"]

    r = await client.get(f"/api/v1/files/{xlsx}/sheet")
    assert r.status_code == 200, r.text
    assert r.json() == {"sheets": [{"name": "Plan", "rows": [["a", "1"]], "cut": False}]}
    assert r.headers["cache-control"] == "private, no-store"
    assert (await client.get(f"/api/v1/files/{csv}/sheet")).json()["sheets"][0]["rows"] == [["चाय", "₹5"]]
    r = await client.get(f"/api/v1/files/{pdf}/sheet")
    assert r.status_code == 422 and r.json()["code"] == "file_type"
    assert (await client.get("/api/v1/files/999999/sheet")).status_code == 404

    client.cookies.clear()
    assert (await client.get(f"/api/v1/files/{xlsx}/sheet")).status_code == 401


async def test_a_board_sheet_only_for_people_on_the_board(client):
    from tests.test_boards import _ids, board_body

    from tests.conftest import HDR

    await make_user("boss@kjsindia.com", permissions=["leads.view", "boards.manage"])
    await make_user("pack@kjsindia.com")
    await make_user("other@kjsindia.com")
    (pack,) = await _ids("pack@kjsindia.com")
    await login(client, "boss@kjsindia.com")
    assert (await client.post("/api/v1/boards", json=board_body(pack, pack), headers=HDR)).status_code == 201
    fid = (
        await client.post(
            "/api/v1/files",
            data={"owner_type": "board", "owner_id": "ABC117-3"},
            files={"file": ("po.csv", b"item,qty\nA,1\n", "text/csv")},
            headers=HDR,
        )
    ).json()["id"]
    await login(client, "pack@kjsindia.com")
    assert (await client.get(f"/api/v1/files/{fid}/sheet")).status_code == 200
    await login(client, "other@kjsindia.com")
    assert (await client.get(f"/api/v1/files/{fid}/sheet")).status_code == 404  # not 403: no hint it exists


async def test_wrong_type_is_refused_before_the_file_is_fetched(client, monkeypatch):
    from app.services import file_service

    await make_user("cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    await login(client, "cat@kjsindia.com")
    pdf = (await _upload(client)).json()["id"]

    async def never(_f):
        raise AssertionError("the file was fetched")

    monkeypatch.setattr(file_service, "content", never)
    r = await client.get(f"/api/v1/files/{pdf}/sheet")
    assert r.status_code == 422 and r.json()["code"] == "file_type"


async def test_too_many_previews_in_an_hour_are_refused(client, monkeypatch):
    _limits(monkeypatch, preview_reads_per_hour=10)
    await make_user("cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    await login(client, "cat@kjsindia.com")
    fid = (await _upload(client, file=("p.csv", b"a\n", "text/csv"))).json()["id"]
    for _ in range(10):
        assert (await client.get(f"/api/v1/files/{fid}/sheet")).status_code == 200
    r = await client.get(f"/api/v1/files/{fid}/sheet")
    assert r.status_code == 429 and r.json()["code"] == "too_many"
