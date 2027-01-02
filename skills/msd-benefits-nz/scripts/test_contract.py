#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import datetime as dt
import importlib.util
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

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("msd_benefits_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_as_int_rejects_non_finite() -> None:
    cli = _load_cli()
    assert cli.as_int("1,234") == 1234
    assert cli.as_int("inf") is None
    assert cli.as_int("-inf") is None
    assert cli.as_int("nan") is None
    assert cli.as_int(float("inf")) is None


def test_fetch_csv_rows_validates_headers_and_allowed_hosts() -> None:
    cli = _load_cli()
    url = cli.DATASETS["national"]["url"]
    good_csv = b"Quarter,Benefit_Group,Count\nDec_19,Jobseeker Support,100\n"
    with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(good_csv, "text/csv", url)) as mocked:
        rows, final = cli.fetch_csv_rows(url)
    assert len(rows) == 1 and final == url
    assert "www.msd.govt.nz" in mocked.call_args.kwargs.get("allowed_hosts", ())

    for bad_body in (b"<html><body>Error</body></html>", b"Wrong,Headers\n1,2\n"):
        with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad_body, "text/html", url)):
            try:
                cli.fetch_csv_rows(url)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for bad CSV/HTML, got {exc.code}"
            else:
                raise AssertionError(f"fetch_csv_rows failed open on {bad_body!r}")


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


class FakeMSD:
    """Serves the captured pages and workbooks in place of the network."""

    def __init__(self) -> None:
        self.books = json.loads((FIXTURES / "msd-workbooks.json").read_text(encoding="utf-8"))
        self.pages = {
            "benefit/index.html": "benefit-index.html",
            "benefit/archive-2021.html": "archive-2021.html",
            "monthly-reporting/": "monthly-index.html",
        }
        self.calls: list[str] = []

    def book_for(self, url: str) -> str | None:
        for part, name in (
            ("national-benefit-tables-june-2021", "national_bridge"),
            ("national-benefit-tables-september-2026", "national"),
            ("-ta-tables-september-2026", "ta"),
            ("sanctions-tables-september-2026", "sanctions"),
            ("nzs-and-vp-tables-september-2026", "nzs"),
            ("monthly-benefits-update-november-2026", "monthly"),
        ):
            if part in url:
                return name
        return None

    def __call__(self, url: str, **_kw):
        self.calls.append(url)
        for ending, name in self.pages.items():
            if url.endswith(ending):
                return (FIXTURES / name).read_bytes(), "text/html", url
        if url.endswith(".csv"):
            return (FIXTURES / "national-dec-19.csv").read_bytes(), "text/csv", url
        name = self.book_for(url)
        assert name, f"unexpected fetch: {url}"
        return make_xlsx(self.books[name]), "application/octet-stream", url


def run(msd: FakeMSD, *argv: str) -> tuple[int, dict, str]:
    """(exit code, JSON, stderr) for one CLI call against the captured data."""
    cli = _load_cli()
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=msd), \
            mock.patch.object(cli, "today", return_value=dt.date(2026, 12, 22)), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main([*argv, "--json"])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, json.loads(out.getvalue() or "{}"), err.getvalue()


def test_default_answer_is_the_current_quarter() -> None:
    """Regression: the default answer was December 2019 (147,464 on Jobseeker)."""
    code, data, err = run(FakeMSD(), "main-benefits", "--group", "Jobseeker Support")
    assert code == 0, err
    assert data["quarter"] == "Sep_26", f"default quarter is {data['quarter']}, not the newest release"
    assert data["total_recipients"] == 220611, data["total_recipients"]
    assert data["period"] == "September 2026" and data["meta"]["latest_data"] == "September 2026"
    assert "september-2026.xlsx" in data["url"]

    code, data, _ = run(FakeMSD(), "main-benefits")
    assert code == 0 and data["total_recipients"] == 417369
    assert {i["Benefit_Group"]: i["count"] for i in data["breakdown"]} == {
        "Jobseeker Support": 220611, "Sole Parent Support": 81480, "Supported Living Payment": 110070,
        "Youth Payment and Young Parent Payment": 1380, "Other Main Benefits": 3828,
    }


def test_newest_release_is_found_not_hard_coded() -> None:
    msd = FakeMSD()
    cli = _load_cli()
    page = (FIXTURES / "benefit-index.html").read_text(encoding="utf-8")
    later = page + page.replace("september-2026", "december-2026")
    found = cli.links(later, "quarterly-benefit-fact-sheets-national-benefit-tables")
    assert max(found, key=cli.mw.period_key) == "Dec_26", found
    # A workbook whose contents are older than its file name is refused.
    msd.book_for = lambda url: "national"  # type: ignore[method-assign]
    with mock.patch.object(Path, "read_bytes", lambda self: later.encode() if "index" in self.name else b""):
        code, data, err = run(msd, "main-benefits")
    assert code == 6 and data["error"]["type"] == "schema_failure" and "Sep_26" in err, (code, err)


def test_history_still_works_and_is_dated() -> None:
    code, data, err = run(FakeMSD(), "main-benefits", "--quarter", "Dec_19", "--gender")
    assert code == 0 and data["quarter"] == "Dec_19" and data["period"] == "December 2019", err
    assert {i["Gender"]: i["count"] for i in data["breakdown"]} == {"Male": 8800, "Female": 6685}


def test_historical_csv_rejects_a_row_truncated_before_count() -> None:
    class TruncatedMSD(FakeMSD):
        def __call__(self, url: str, **kwargs):
            body, content_type, final_url = super().__call__(url, **kwargs)
            assert body.endswith(b",856\r\n")
            return body.removesuffix(b",856\r\n"), content_type, final_url

    args = ("main-benefits", "--quarter", "Dec_19")
    code, data, err = run(FakeMSD(), *args)
    assert code == 0 and data["total_recipients"] == 15485, (data, err)
    code, data, err = run(TruncatedMSD(), *args)
    assert code == 6 and data["results"] == [] and data["error"]["type"] == "schema_failure", (code, data, err)
    assert "count" in data["error"]["message"], data


def test_historical_csv_requires_requested_breakdown_columns() -> None:
    class NoGenderMSD(FakeMSD):
        def __call__(self, url: str, **kwargs):
            body, content_type, final_url = super().__call__(url, **kwargs)
            body = body.replace(b",Gender,", b",").replace(b",Female,", b",").replace(b",Male,", b",")
            return body, content_type, final_url

    args = ("main-benefits", "--quarter", "Dec_19")
    code, data, err = run(NoGenderMSD(), *args)
    assert code == 0 and data["total_recipients"] == 15485, (data, err)
    code, data, err = run(NoGenderMSD(), *args, "--gender")
    assert code == 6 and data["results"] == [] and data["error"]["type"] == "schema_failure", (code, data, err)
    assert "missing required columns: Gender" in err, err


def test_breakdowns_and_subgroups() -> None:
    _, data, _ = run(FakeMSD(), "main-benefits", "--group", "jobseeker", "--age")
    assert data["breakdown"][0] == {"Age_Group": "18-24 years", "count": 47889}
    _, data, _ = run(FakeMSD(), "main-benefits", "--group", "jobseeker", "--subgroup")
    assert [i["count"] for i in data["breakdown"]] == [121416, 99192]
    _, data, _ = run(FakeMSD(), "main-benefits", "--ethnicity")
    assert data["breakdown"][-1]["Ethnicity"] == "Ethnicity not specified" and "total response" in data["note"]
    code, data, _ = run(FakeMSD(), "main-benefits", "--age", "--gender")
    assert code == 7 and data["error"]["type"] == "unsupported_operation"


def test_trend_joins_all_three_sources_without_a_gap() -> None:
    code, data, err = run(FakeMSD(), "trend", "--group", "Jobseeker Support")
    assert code == 0, err
    series = {p["quarter"]: p["count"] for p in data["series"]}
    assert series["Jun_20"] == 190455 and series["Sep_21"] == 193635 and series["Sep_26"] == 220611
    assert data["latest"]["quarter"] == "Sep_26" and not data["warnings"]
    _, data, _ = run(FakeMSD(), "trend", "--group", "Other Main Benefits")
    assert "BREAK" in data["note"]


def test_area_names_are_matched_never_guessed() -> None:
    code, data, err = run(FakeMSD(), "area", "far north", "--group", "Jobseeker Support")
    assert code == 0 and data["area"] == "Far North District" and data["total_recipients"] == 6255, err
    code, data, _ = run(FakeMSD(), "area", "Opotiki")
    assert code == 0 and data["area"] == "Ōpōtiki District"
    # "North" is part of one name only, but it is not that district's name.
    for wanted, message in (("Hutt", "Lower Hutt City, Upper Hutt City"), ("North", "Similar names: Far North District"), ("Narnia", "unknown"), ("Total", "unknown")):
        code, data, err = run(FakeMSD(), "area", wanted)
        assert code == 2 and message in err and data["results"] == [], (wanted, err)


def test_years_outside_this_century_and_unreadable_counts_are_refused() -> None:
    for quarter in ("Sep 1926", "September 2126"):
        code, data, err = run(FakeMSD(), "main-benefits", "--quarter", quarter)
        assert code == 2 and data["results"] == [], (quarter, err)
    cli = _load_cli()
    good = b"Quarter,Benefit_Group,Count\nDec_19,X,1\n"
    for body, expected in ((good, None), (good + b"Dec_19,Y,S\n", 6), (good + b"Dec_19,Y,\n", 6)):
        with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/csv", "x")):
            try:
                rows, _ = cli.fetch_csv_rows("x", required_columns={"Count"})
                assert expected is None and len(rows) == 1, body
            except SystemExit as exc:
                assert exc.code == expected, (body, exc.code)


def test_sanctions_and_monthly() -> None:
    code, data, err = run(FakeMSD(), "sanctions")
    assert code == 0, err
    assert data["breakdown"][-1] == {"quarter": "Sep_26", "Benefit_Group": "Total", "count": 12306}
    # Quarters stored as Excel date serials are read as dates.
    _, data, _ = run(FakeMSD(), "sanctions", "--by", "traffic-light", "--quarter", "Sep_24")
    assert data["breakdown"][0] == {"quarter": "Sep_24", "Colour": "Green", "count": 325608}
    # MSD prints "-" where it published nothing: not zero.
    _, data, _ = run(FakeMSD(), "sanctions", "--by", "obligation-failures", "--quarter", "Sep_21")
    assert data["breakdown"][0]["count"] is None and data["breakdown"][0]["status"] == "not_published"

    code, data, err = run(FakeMSD(), "monthly")
    assert code == 0 and data["month"] == "Nov_26", err
    rows = {(i["parent"], i["Benefit"]): i for i in data["breakdown"]}
    assert rows[("All main benefits", "Jobseeker Support (JS)")]["count"] == 218712
    assert rows[("Supported Living Payment", "Health Condition or Disability")]["count"] == 99264
    assert rows[(None, "All main benefits")]["same_month_last_year"] == {"month": "Nov_25", "count": 414975}
    code, _, err = run(FakeMSD(), "monthly", "--month", "Jan_20")
    assert code == 2 and "covers Oct_25 to Nov_26" in err

    code, data, _ = run(FakeMSD(), "nz-super", "--age-group", "--group", "veteran")
    assert code == 0 and data["total_recipients"] == 4641
    assert data["breakdown"][-1] == {"Age_group2": "90 years and over", "count": 642}


def test_workbook_reader_fails_closed() -> None:
    cli = _load_cli()
    mw = cli.mw
    assert mw.count_item("S") == {"count": None, "status": "suppressed"}
    assert mw.count_item("8,376") == {"count": 8376}
    for bad in ("2+Q45:U4632", "nan"):
        try:
            mw.value(bad)
        except mw.WorkbookError:
            continue
        raise AssertionError(f"{bad!r} was accepted as a number")
    # Counts that happen to be valid date serials stay data.
    header, data = ["", "Benefit", "Jun-26", "Sep-26"], ["", "Sole Parent Support", "45876", "49481"]
    (table,) = mw.parse_tables("x", [header, data])
    assert table.rows[0].cells == {"Jun_26": "45876", "Sep_26": "49481"}
    try:
        mw.Workbook(b"<html>blocked</html>")
    except mw.WorkbookError:
        pass
    else:
        raise AssertionError("an HTML page was read as a workbook")

    # A renamed column is an error, not an empty answer.
    msd = FakeMSD()
    row = msd.books["national"]["Summary table-current"]["5"]
    row[row.index("Jobseeker Support")] = "Job Support"
    code, data, _ = run(msd, "main-benefits")
    assert code == 6 and data["error"]["type"] == "schema_failure"
    # So is an index page with no workbook links.
    with mock.patch.object(Path, "read_bytes", lambda self: b"<html></html>"):
        code, _, err = run(FakeMSD(), "main-benefits")
    assert code == 6 and "no current national workbook" in err


def test_stale_release_is_flagged() -> None:
    cli = _load_cli()
    with mock.patch.object(cli, "today", return_value=dt.date(2026, 12, 22)):
        assert cli.staleness("Sep_26", 6) == []
    with mock.patch.object(cli, "today", return_value=dt.date(2027, 12, 22)):
        assert "15 months ago" in cli.staleness("Sep_26", 6)[0]


def test_unknown_quarters_exit_2() -> None:
    for quarter in ("Sep_99", "Dec_26", "Nov_26", "nonsense"):
        code, data, err = run(FakeMSD(), "main-benefits", "--quarter", quarter)
        assert code == 2 and data["error"]["code"] == 2, (quarter, code)
        assert f"no rows for quarter '{quarter}'" in err and "Available quarters:" in err, err
    msd = FakeMSD()
    code, _, err = run(msd, "main-benefits", "--quarter", "Mar_14")
    assert code == 2 and "Available quarters:" in err
    assert len(msd.calls) == 1, "the CSV was downloaded more than once"


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    tests = [f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    for test in tests:
        test()
    print(f"[PASS] msd-benefits-nz: {len(tests)} fixture and contract tests")
    raise SystemExit(0)
