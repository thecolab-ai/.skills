#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli  # noqa: E402
import msd_housing  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def make_xlsx(sheets: dict[str, dict[str, list[str]]]) -> bytes:
    """A real XLSX file holding trimmed rows captured from MSD's workbooks."""
    strings: list[str] = []

    def cell(row: int, column: int, value: str) -> str:
        ref = f"{'A' if column > 25 else ''}{chr(65 + column % 26)}{row}"
        if re.fullmatch(r"-?\d+(\.\d+)?", value):
            return f'<c r="{ref}"><v>{value}</v></c>'
        strings.append(value)
        return f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>'

    parts = {}
    for number, rows in enumerate(sheets.values(), start=1):
        body = "".join(
            f'<row r="{r}">' + "".join(cell(int(r), c, v) for c, v in enumerate(values) if v) + "</row>"
            for r, values in rows.items()
        )
        parts[f"xl/worksheets/sheet{number}.xml"] = f'<worksheet xmlns="{MAIN_NS}"><sheetData>{body}</sheetData></worksheet>'
    parts["xl/workbook.xml"] = (
        f'<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}"><sheets>'
        + "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(sheets, start=1))
        + "</sheets></workbook>"
    )
    parts["xl/_rels/workbook.xml.rels"] = "<Relationships>" + "".join(
        f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)
    ) + "</Relationships>"
    parts["xl/sharedStrings.xml"] = (
        f'<sst xmlns="{MAIN_NS}">' + "".join(f'<si><t xml:space="preserve">{escape(v)}</t></si>' for v in strings) + "</sst>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    return out.getvalue()


PAGES = {
    "housing-register.html": ("2026/housing-register-september-2026.xlsx",),
    "monthly-housing-reporting.html": (
        "datafiles/2026/sh-national-monthly-nov-2026.xlsx", "datafiles/2026/eh-national-monthly-nov-2026.xlsx",
    ),
    "emergency-housing.html": ("datafiles/2026/emergency-housing-grants-tla-sep-2026.xlsx",),
}
BOOKS = {
    "housing-register-sep": "register", "sh-national": "register_monthly",
    "eh-national": "emergency_monthly", "grants-tla": "emergency_areas",
}


def load_books() -> dict:
    return json.loads((FIXTURES / "msd-housing-workbooks.json").read_text(encoding="utf-8"))


def run(*argv: str, books: dict | None = None, pages: dict | None = None) -> tuple[int, dict, str]:
    """(exit code, JSON, stderr) for one CLI call against trimmed real rows."""
    data = books or load_books()

    def fake(url: str, **_kw):
        for name, files in (PAGES if pages is None else pages).items():
            if url.endswith("/" + name):
                return "".join(f'<a href="/documents/{f}">x</a>' for f in files).encode(), "text/html", url
        name = next(v for k, v in BOOKS.items() if k in url)
        return make_xlsx(data[name]), "application/octet-stream", url

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(msd_housing.nzfetch, "fetch_bytes", side_effect=fake), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main([*argv, "--json"])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, json.loads(out.getvalue() or "{}"), err.getvalue()


def test_two_register_totals_are_labelled_apart() -> None:
    code, data, err = run("register")
    assert code == 0, err
    counts = {r["population"]: r["count"] for r in data["records"]}
    assert counts == {"Housing Register": 19035, "Transfer Register": 5421, "Social Housing Register": 24453}
    assert all(r["definition"] for r in data["records"]) and data["as_at"] == "November 2026"
    for argv in (["--by", "priority"], ["--area", "far north"]):
        _, data, _ = run("register", *argv)
        assert data["population"] == "Housing Register" and "not counted" in data["note"]


def test_register_breakdowns() -> None:
    _, data, _ = run("register", "--by", "priority")
    assert data["total"] == {"count": 18837} and [r["count"] for r in data["records"]] == [17337, 1497]
    code, data, err = run("register", "--area", "far north", "--by", "bedrooms")
    assert code == 0, err
    assert data["area"] == "Far North District" and data["total"] == {"count": 372}
    assert data["records"][0] == {"bedrooms": "1 bedroom", "count": 201}
    _, data, _ = run("register", "--area", "auckland super city")
    assert data["area"] == "Auckland City"
    assert data["series"][0] == {"as_at": "September 2021", "count": 8376}, "counts stored as text"


def test_suppressed_values_stay_suppressed() -> None:
    """The total is 6 and the one-bedroom count is 6: the gap is never filled in."""
    _, data, _ = run("register", "--area", "Carterton", "--by", "bedrooms")
    assert data["total"] == {"count": 6}
    assert data["records"][1] == {"bedrooms": "2 bedrooms", "count": None, "status": "suppressed"}
    _, data, _ = run("emergency-housing", "--area", "Ashburton")
    households = next(r for r in data["records"] if r["measure"].startswith("households"))
    assert households["value"] is None and households["status"] == "suppressed"


def test_emergency_housing() -> None:
    code, data, err = run("emergency-housing")
    assert code == 0, err
    values = {r["measure"]: r["value"] for r in data["records"]}
    assert values["Number of EHGs granted"] == 1512 and values["Number of households in EH at the month end"] == 441
    _, data, _ = run("emergency-housing", "--area", "Christchurch")
    assert data["as_at"] == "September 2026" and data["records"][0]["value"] == 453
    code, data, _ = run("emergency-housing", "--area", "Christchurch", "--trend")
    assert code == 7 and data["error"]["type"] == "unsupported_operation"


def test_bad_input_and_changed_files_fail_closed() -> None:
    for argv in (["--type", "auckland-board"], ["--type", "ta", "--by", "priority"]):
        code, data, err = run("register", *argv)
        assert code == 2 and "--type needs --area" in err and data["results"] == [], (argv, err)
    # "North" is part of one name only, but it is not that district's name.
    for wanted, message in (("Hutt", "Lower Hutt City, Upper Hutt City"), ("North", "Similar names: Far North District"), ("Narnia", "unknown"), ("Total", "unknown")):
        code, data, err = run("register", "--area", wanted)
        assert code == 2 and message in err and data["results"] == [], (wanted, err)
    code, _, err = run("register", pages={"monthly-housing-reporting.html": ()})
    assert code == 6 and "no sh-national-monthly workbook linked" in err

    books = load_books()
    books["register_monthly"]["Social Housing"]["12"][1] = "Combined Register"
    code, _, err = run("register", books=books)
    assert code == 6 and "three register totals" in err

    # Sheets that disagree about an area's total are not reported.
    books = load_books()
    row = next(r for r in books["register"]["TA - priority"].values() if "Far North District" in r)
    row[-1] = "999"
    code, _, err = run("register", "--area", "far north", "--by", "priority", books=books)
    assert code == 6 and "disagree" in err

    # A file whose contents are older than its name is refused.
    late = {"monthly-housing-reporting.html": ("sh-national-monthly-dec-2026.xlsx",)}
    code, _, err = run("register", pages=late)
    assert code == 6 and "but the file name says Dec_26" in err


def test_reader_matches_the_benefits_skill() -> None:
    """Both skills carry the same workbook reader; a fix in one belongs in both."""
    other = REPO_ROOT / "skills" / "msd-benefits-nz" / "scripts" / "msd_workbook.py"
    if other.is_file():
        assert other.read_bytes() == (Path(__file__).resolve().parent / "msd_workbook.py").read_bytes()


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for test in tests:
        test()
    print(f"[PASS] public-housing-nz: {len(tests)} fixture and contract tests")
    raise SystemExit(0)
