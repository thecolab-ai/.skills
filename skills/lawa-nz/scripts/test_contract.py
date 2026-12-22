#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from xml.sax.saxutils import escape

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("lawa_nz_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_card_parser_multi_p_and_state_reset() -> None:
    cli = _load_cli()
    single = cli.CardParser()
    single.feed(
        '<a href="/swim/beach-1"><h6>Beach One</h6><p>Wellington</p><p>Extra note</p>'
        '<span class="grade-icon--label">Good</span></a>'
    )
    assert single.in_p is False, "in_p stayed True after second </p> and </a>"
    assert single.cards[0]["subtitle"] == "Wellington"
    assert single.cards[0]["grade"] == "Good"

    parser = cli.CardParser()
    parser.feed(
        '<a href="/swim/beach-1"><h6>Beach One</h6><p>Wellington</p><p>Extra note</p>'
        '<span class="grade-icon--label">Good</span></a>'
        '<a href="/swim/beach-2"><h6>Beach Two</h6><p>Auckland</p>'
        '<span class="grade-icon--label">Caution</span></a>'
    )
    assert len(parser.cards) == 2
    assert parser.in_p is False and parser.in_h is False and parser.in_grade is False
    assert parser.cards[0]["subtitle"] == "Wellington"
    assert parser.cards[0]["grade"] == "Good", f"multi-p leaked into grade: {parser.cards[0]}"
    assert parser.cards[1]["title"] == "Beach Two", f"state bled into card 2: {parser.cards[1]}"
    assert parser.cards[1]["subtitle"] == "Auckland", f"state bled into card 2: {parser.cards[1]}"
    assert parser.cards[1]["grade"] == "Caution", f"state bled into card 2: {parser.cards[1]}"

    # Unclosed tag inside first card must reset on </a>
    p2 = cli.CardParser()
    p2.feed('<a href="/swim/a"><h6>Card A</h6><p>Unclosed</a><a href="/swim/b"><h6>Card B</h6><p>Clean</p></a>')
    assert len(p2.cards) == 2
    assert p2.cards[1]["title"] == "Card B", f"unclosed tag bled across </a>: {p2.cards[1]}"
    assert p2.cards[1]["subtitle"] == "Clean", f"unclosed tag bled across </a>: {p2.cards[1]}"


def test_commands_fail_closed_on_unexpected_json_shapes() -> None:
    cli = _load_cli()
    with mock.patch.object(cli, "get", return_value=({"error": "bad"}, "https://www.lawa.org.nz/x")):
        try:
            cli.cmd_river(SimpleNamespace(query=None, limit=5, json=True))
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for bad river payload, got {exc.code}"
        else:
            raise AssertionError("cmd_river failed open on dict payload")

    for bad in (None, [], {"TotalResultCount": 0}, {"ResultList": [123]}):
        with mock.patch.object(cli, "get", return_value=(bad, "https://www.lawa.org.nz/x")):
            try:
                cli.cmd_swim(SimpleNamespace(query=None, limit=5, json=True))
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for bad swim payload {bad!r}, got {exc.code}"
            else:
                raise AssertionError(f"cmd_swim failed open on {bad!r}")

    with mock.patch.object(cli, "get", side_effect=[({"bad": 1}, "u1"), ([], "u2")]):
        try:
            cli.cmd_ind(SimpleNamespace(lawa_id=None, parameter=None, limit=5, json=True))
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for bad indicator payload, got {exc.code}"
        else:
            raise AssertionError("cmd_ind failed open on dict payload")


GROUNDWATER_SITE = "LAWA-102083"

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
FILES = {
    "air": "lawa-air-quality_download-data_v2.xlsx",
    "lakes": "lawa-lake-quality-dataset_2nov2026.xlsx",
    "groundwater": "lawa-groundwater-quality-dataset_27oct2026.xlsx",
    "estuaries": "lawa-estuary-health-monitoring-dataset_oct2026.xlsx",
    "swim-history": "lawa-recreational-water-quality-monitoring-data-2020-2026_3nov2026.xlsx",
}


def _xlsx(sheets: dict) -> bytes:
    """Write rows the way Excel does: shared strings, plain numbers, missing blanks."""
    strings: dict[str, int] = {}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as book:
        tags, rels = [], []
        for number, (name, rows) in enumerate(sheets.items(), 1):
            lines = []
            for r, row in enumerate(rows, 1):
                cells = []
                for c, value in enumerate(row):
                    if value is None:
                        continue
                    ref = f"{chr(65 + c)}{r}"
                    if re.fullmatch(r"-?\d+(\.\d+)?(E-?\d+)?", value):
                        cells.append(f'<c r="{ref}"><v>{value}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="s"><v>{strings.setdefault(value, len(strings))}</v></c>')
                lines.append(f'<row r="{r}">{"".join(cells)}</row>')
            book.writestr(f"xl/worksheets/sheet{number}.xml", f'<worksheet><sheetData>{"".join(lines)}</sheetData></worksheet>')
            tags.append(f'<sheet name="{escape(name)}" sheetId="{number}" r:id="rId{number}"/>')
            rels.append(f'<Relationship Id="rId{number}" Target="worksheets/sheet{number}.xml"/>')
        book.writestr("xl/workbook.xml", f'<workbook><sheets>{"".join(tags)}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", f'<Relationships>{"".join(rels)}</Relationships>')
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
    return out.getvalue()


def _run(cli, argv: list[str], change=None, page: str | None = None) -> tuple[int, dict, str]:
    """Run a workbook command offline. change may edit the fixture sheets first."""
    data = json.loads((FIXTURES / "workbooks.json").read_text(encoding="utf-8"))
    if change:
        change(data)
    listing = page or "".join(f'<a href="/media/abc/{name}">Download</a>' for name in FILES.values())

    def fetch(url, _accept):
        if url.endswith("/download-data"):
            return listing.encode()
        return _xlsx(data[next(key for key, name in FILES.items() if url.endswith(name))])

    out, err = io.StringIO(), io.StringIO()
    with (
        tempfile.TemporaryDirectory() as cache,
        mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}),
        mock.patch.object(cli.workbooks, "_fetch", side_effect=fetch),
        mock.patch.object(sys, "argv", ["cli.py", *argv]),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = int(exc.code or 0)
    text = out.getvalue()
    return code, json.loads(text) if "--json" in argv and text else {}, text


def test_workbook_commands() -> None:
    cli = _load_cli()
    code, data, _ = _run(cli, ["air", "--site", "timaru", "--samples", "2", "--json"])
    site = data["results"][0]
    assert code == 0 and site["region"] == "Canterbury" and site["last_sample"] == "2016-01-03", site
    assert site["by_year"][0] == {"indicator": "PM10", "year": 2016, "days_measured": 3, "days_without_a_figure": 0, "days_with_conflicting_readings": 0, "average": 14.3, "highest_day": 16.071, "highest_day_date": "2016-01-01", "units": "µg/m³"}, site["by_year"]
    assert site["samples_truncated"] is True and site["trends"][0]["to_year"] == 2025, site
    assert "do not represent the whole town" in data["meta"]["warnings"][0]

    answers = [_run(cli, ["air", "--site", "timaru", "--from", start, "--to", end, "--samples", "9", "--json"])[1]["results"]
               for start, end in (("2016-01-02", "2016-01-03"), ("20160102", "20160103"), ("2015-W53-6", "2015-W53-7"))]
    assert answers[0][0]["samples_in_range"] == 4 and answers[0] == answers[1] == answers[2], answers

    code, data, _ = _run(cli, ["lakes", "--site", "rotorua", "--json"])
    lake = data["results"][0]
    assert code == 0 and lake["latest"][0]["time_zone"] == "UTC" and "T" in lake["latest"][0]["sampled"], lake["latest"][0]
    assert [t["year"] for t in lake["trophic_level_index"]] == [2011, 2025], lake["trophic_level_index"]  # source repeats rows
    # Lake Forsyth's id also carries two other sites, with -99 for "not calculated".
    code, data, _ = _run(cli, ["lakes", "--site", "ECAN-00347", "--json"])
    assert data["results"][0]["trophic_level_index"][0] == {"year": 2011, "score": 5.8}, data["results"][0]["trophic_level_index"]
    assert "-99" not in json.dumps(data["results"])

    code, data, text = _run(cli, ["groundwater", "--site", GROUNDWATER_SITE, "--samples", "50", "--json"])
    assert code == 0 and "Landowner" not in text, "a council site name reached the output"
    low = [s for s in data["results"][0]["samples"] if s["limit"] == "below"]
    assert low and low[0]["value"].startswith("<") and low[0]["number"] > 0, data["results"][0]["samples"]

    code, data, _ = _run(cli, ["estuaries", "--site", "tamaki", "--json"])  # Tāmaki
    mud = next(s for s in data["results"][0]["latest"] if s["indicator"] == "Mud_content")
    assert code == 0 and mud["units"] == "%", mud

    code, data, _ = _run(cli, ["swim-history", "--site", "hikuwai", "--json"])
    season = data["results"][0]["by_season"][0]
    assert code == 0 and season["season"] == "2020/21" and season["tests"] == season["green"] + season["amber"] + season["red"], season
    assert "not today's conditions" in data["meta"]["warnings"][0]
    code, data, _ = _run(cli, ["swim-history", "--site", "akaroa", "--samples", "9", "--result", "red", "--json"])
    assert any(s["value"] == ">24200" and s["limit"] == "above" for s in data["results"][0]["samples"]), data["results"][0]["samples"]


def test_a_sample_without_a_figure_is_not_a_measurement() -> None:
    """Regression: NaN and * were shown as readings with units, and yearly averages left them out without a word."""
    cli = _load_cli()

    def marked(count):
        def change(data):
            done = 0
            for rows in data["air"].values():
                if "PM10" not in {cell for row in rows for cell in row} or "Timaru" not in str(rows):
                    continue
                names = rows[0]
                figure = names.index("Concentration (µg/m3)") if "Concentration (µg/m3)" in names else None
                for row in rows[1:]:
                    if figure is not None and "PM10" in row and "Timaru" in str(row) and done < count:
                        row[figure] = "NaN"
                        done += 1
            assert done == min(count, 3), done
        return change

    code, data, _ = _run(cli, ["air", "--site", "timaru", "--indicator", "PM10", "--samples", "9", "--json"], marked(1))
    site = data["results"][0]
    year = next(y for y in site["by_year"] if y["indicator"] == "PM10")
    lost = [s for s in site["samples"] if s["number"] is None]
    assert code == 0 and (year["days_measured"], year["days_without_a_figure"]) == (2, 1), year
    assert [(s["value"], s["units"]) for s in lost] == [("no figure (NaN)", None)], lost
    assert any("1 of" in text and "yearly averages" in text for text in data["meta"]["warnings"]), data["meta"]["warnings"]
    # A year with no readable day stays in the list, with no average.
    argv = ["air", "--site", "timaru", "--indicator", "PM10"]
    year = next(y for y in _run(cli, [*argv, "--json"], marked(99))[1]["results"][0]["by_year"] if y["indicator"] == "PM10")
    assert (year["days_measured"], year["average"], year["highest_day"]) == (0, None, None), year
    assert "PM10: no average, 3 without a figure" in _run(cli, argv, marked(99))[2]
    # '<ALD' is below what the laboratory can detect: a limit, not a gap.
    reading = cli.workbooks.reading
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    shown = [reading(db.execute("SELECT ? AS value, ? AS censor", pair).fetchone()) for pair in (("<ALD", ""), ("*", ""), ("NA", ""), ("", ""))]
    assert [(r["value"], r["limit"]) for r in shown] == [("<ALD", "below"), ("no figure (*)", None), ("no figure (NA)", None), ("not stated", None)], shown


def test_a_day_with_two_readings_is_one_day() -> None:
    cli = _load_cli()
    argv = ["air", "--site", "timaru", "--indicator", "PM10", "--to", "2016-12-31"]

    def second(value):
        def change(data):
            sheet = data["air"]["Monitoring dataset"]
            sheet.insert(2, [*sheet[1][:-1], value])  # 2016-01-01 again; the first reading is 16.071
        return change

    # The same reading twice is one day.
    before = _run(cli, [*argv, "--json"])[1]["results"][0]
    code, data, _ = _run(cli, [*argv, "--json"], second("16.071"))
    assert code == 0 and data["results"][0]["by_year"] == before["by_year"], data
    assert not any("different readings" in w for w in data["meta"]["warnings"]), data
    # A blank beside a reading does not undo the reading.
    assert _run(cli, [*argv, "--json"], second("NA"))[1]["results"][0]["by_year"] == before["by_year"]
    # Two different readings: not two days, not in the average, and said.
    code, data, _ = _run(cli, [*argv, "--json"], second("32.7"))
    site = data["results"][0]
    year = site["by_year"][0]
    assert (year["days_measured"], year["days_with_conflicting_readings"]) == (2, 1), year
    assert year["highest_day"] == 14.908 and year["average"] == 13.4, year
    assert site["conflicting_readings"] == ["PM10 on 2016-01-01 (16.071 and 32.7)"], site
    assert any("PM10 on 2016-01-01 (16.071 and 32.7)" in w and w.startswith("INCOMPLETE") for w in data["meta"]["warnings"]), data
    # When that day is all there is, both readings are given and there is no average.
    day = [*argv[:-2], "--from", "2016-01-01", "--to", "2016-01-01"]
    code, data, _ = _run(cli, [*day, "--json"], second("32.7"))
    assert sorted(item["number"] for item in data["results"][0]["latest"]) == [16.071, 32.7], data
    _, _, text = _run(cli, day, second("32.7"))
    assert "2016 PM10: no average, 1 left out for conflicting readings" in text and "32.7" in text and "16.071" in text, text


def test_every_result_on_the_latest_day_is_given() -> None:
    cli = _load_cli()
    header = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "workbooks.json").read_text())["swim-history"]["MonitoringData 2020-26"]
    value, result, kind = (header[0].index(name) for name in ("Value", "SwimmingIconResult", "SampleType"))
    column = header[0].index("SampleDate")
    newest = max((row for row in header[1:] if row[3] == "EBOP-10040"), key=lambda row: float(row[column]))

    def change(data):
        row = list(newest)
        row[value], row[result], row[kind] = "1904", "red", "Follow-up"
        data["swim-history"]["MonitoringData 2020-26"].append(row)

    code, data, _ = _run(cli, ["swim-history", "--site", "EBOP-10040", "--json"], change)
    assert code == 0 and {"green", "red"} <= {item["result"] for item in data["results"][0]["latest"]}, data["results"][0]["latest"]
    assert any("more than one result for the latest day" in w and "1904" in w for w in data["meta"]["warnings"]), data["meta"]
    # A failed follow-up test is not in the season counts, so the text must say it was left out.
    _, _, text = _run(cli, ["swim-history", "--site", "EBOP-10040"], change)
    assert "(Follow-up test)" in text and "non-routine tests are not in the season counts" in text, text


def test_lake_text_keeps_every_result_of_the_latest_day_and_every_year() -> None:
    cli = _load_cli()
    book = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "workbooks.json").read_text())["lakes"]
    sheet = next(name for name in book if name.startswith("MonitoringDataset"))
    header = book[sheet][0]
    site, indicator, sampled, value = (header.index(name) for name in ("LawaSiteID", "Indicator", "SampleDateTime", "Value"))
    newest = max((row for row in book[sheet][1:] if row[site] == "EBOP-00098" and row[indicator] == "Chl-a"), key=lambda row: float(row[sampled]))
    tli = book["TLI"][0]
    lake = next(row for row in book["TLI"][1:] if row[tli.index("LawaSiteID")] == "EBOP-00098" and "Rotorua" in row[tli.index("Lake")])

    def change(data):
        day = int(float(newest[sampled]))
        for hour, figure in ((9, "3.1"), (15, "7.5")):
            row = list(newest)
            row[sampled], row[value] = str(day + 1 + hour / 24), figure
            data["lakes"][sheet].append(row)
        for year in range(2001, 2010):
            row = list(lake)
            row[tli.index("TLI_hYear")], row[tli.index("TLI_Score")] = str(year), "4.2"
            data["lakes"]["TLI"].append(row)

    argv = ["lakes", "--site", "EBOP-00098", "--indicator", "Chl-a"]
    code, data, _ = _run(cli, [*argv, "--json"], change)
    assert code == 0 and [s["value"] for s in data["results"][0]["latest"]] == ["7.5", "3.1"], data["results"]
    assert any("more than one result for the latest day" in w and "7.5 and 3.1" in w for w in data["meta"]["warnings"]), data["meta"]
    _, _, text = _run(cli, [*argv, "--samples", "1"], change)
    assert "Chl-a: 3.1" in text and "Chl-a: 7.5" in text, text
    assert all(f"{year}: 4.2" in text for year in range(2001, 2010)), text
    assert "only the newest 1 samples are listed" in text, text


def test_summary_figures_are_found_and_dated() -> None:
    cli = _load_cli()
    # Ammoniacal nitrogen is on the groundwater state sheet but is never on the sample sheet.
    code, data, _ = _run(cli, ["groundwater", "--site", "LAWA-102083", "--indicator", "Ammoniacal nitrogen", "--json"])
    assert code == 0 and [s["indicator"] for s in data["results"][0]["state"]] == ["Ammoniacal nitrogen"], data
    assert any("no individual samples of Ammoniacal nitrogen" in w for w in data["meta"]["warnings"]), data["meta"]
    code, data, _ = _run(cli, ["groundwater", "--site", "LAWA-102083", "--indicator", "nonsense", "--json"])
    assert code == 2 and "Ammoniacal nitrogen" in data["error"]["message"], data
    # An exact sample name must not pull in others that only contain it: pH is inside "phosphorus".
    lake = ["lakes", "--site", "EBOP-00098"]
    code, data, _ = _run(cli, [*lake, "--indicator", "chl-a", "--json"])
    assert code == 0 and {s["indicator"] for s in data["results"][0]["latest"]} == {"Chl-a"}, data
    # LAWA's state figure carries its own year, whatever dates were asked for.
    _, _, text = _run(cli, [*lake, "--indicator", "Chl-a", "--to", "2018-12-31"])
    assert re.search(r"T\d\d:\d\d (NZST|UTC)  Chl-a:", text), text
    assert "state Chl-a, water year to June 2025:" in text and "not worked out from the dates asked for" in text, text


def test_blank_periods_and_mixed_time_zones() -> None:
    cli = _load_cli()
    book = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "workbooks.json").read_text())["lakes"]
    sheet = next(name for name in book if name.startswith("MonitoringDataset"))
    head = book[sheet][0]
    site, indicator, sampled, zone, value = (head.index(n) for n in ("LawaSiteID", "Indicator", "SampleDateTime", "Timezone", "Value"))
    newest = max((r for r in book[sheet][1:] if r[site] == "EBOP-00098" and r[indicator] == "Chl-a"), key=lambda r: float(r[sampled]))
    argv = ["lakes", "--site", "EBOP-00098", "--indicator", "Chl-a"]

    def blank(data):
        for name, column in (("State", "hYear"), ("Trend", "TrendPeriod_years"), ("TLI", "TLI_hYear")):
            rows = data["lakes"][name]
            for row in rows[1:]:
                row[rows[0].index(column)] = None

    code, data, _ = _run(cli, [*argv, "--json"], blank)
    assert code == 0 and data["results"][0]["state"][0]["to_year"] is None and data["results"][0]["state"][0]["band"], data
    code, _, text = _run(cli, argv, blank)
    assert code == 0 and "state Chl-a, period not given in the file: band" in text and "year not given:" in text, text

    # Something unreadable is not a blank: say the file changed.
    for name, column in (("State", "hYear"), ("Trend", "TrendPeriod_years"), ("TLI", "TLI_hYear")):
        for bad in ("Pending", "#N/A", "2024.5", "No", "None", "0"):
            def broken(data, name=name, column=column, bad=bad):
                rows = data["lakes"][name]
                for row in rows[1:]:
                    row[rows[0].index(column)] = bad

            code, data, _ = _run(cli, [*argv, "--json"], broken)
            assert code == 6 and bad in data["error"]["message"], (name, bad, data)

    def across(data):
        for offset, mark, figure in ((19 / 24, "UTC - derived", "3.1"), (1 + 7 / 24, "NZST", "7.5")):
            row = list(newest)
            row[sampled], row[zone], row[value] = str(int(float(newest[sampled])) + 1 + offset), mark, figure
            data["lakes"][sheet].append(row)

    # The date filter leaves one of the pair out; the doubt about the other stays.
    last = _run(cli, [*argv, "--json"], across)[1]["results"][0]["last_sample"][:10]
    for dates in (["--from", last], []):
        site = _run(cli, [*argv, *dates, "--samples", "1", "--json"], across)[1]["results"][0]
        assert site["samples"][0]["value"] == "7.5" and site["order_uncertain_for"] == ["Chl-a"], (dates, site)

    # The same at the other edge: the shown sample is the earlier of the pair.
    before = (dt.date.fromisoformat(last) - dt.timedelta(days=1)).isoformat()
    site = _run(cli, [*argv, "--to", before, "--samples", "1", "--json"], across)[1]["results"][0]
    assert site["samples"][0]["value"] == "3.1" and site["order_uncertain_for"] == ["Chl-a"], site

    def mixed(data):
        for hour, mark, figure in ((9, "UTC", "3.1"), (16, "NZST", "7.5")):
            row = list(newest)
            row[sampled], row[zone], row[value] = str(int(float(newest[sampled])) + 1 + hour / 24), mark, figure
            data["lakes"][sheet].append(row)

    code, data, _ = _run(cli, [*argv, "--samples", "1", "--json"], mixed)
    assert code == 0 and data["results"][0]["order_uncertain_for"] == ["Chl-a"], data
    assert any(w.startswith("ORDER UNCERTAIN") for w in data["meta"]["warnings"]), data["meta"]
    assert len(data["results"][0]["latest"]) == 2, data
    assert _run(cli, [*argv, "--json"])[1]["results"][0]["order_uncertain_for"] == []


def test_an_air_site_with_only_a_trend_is_not_missing() -> None:
    cli = _load_cli()

    def add(data):
        for year, trend in (("2024", "Not available (not enough data available)"), ("2023", "Older result")):
            data["air"]["Ten-year trends"].append(["Westland", "Example Council", "Example Town", "Trend Street", "LAWA-999001", "PM10", year, trend])

    for wanted in (["--site", "LAWA-999001"], ["--site", "trend street"], ["--region", "westland"]):
        code, data, _ = _run(cli, ["air", *wanted, "--samples", "5", "--json"], add)
        assert code == 0 and [s["site_id"] for s in data["results"]] == ["LAWA-999001"], (wanted, data)
        site = data["results"][0]
        assert site["trends"] == [{"indicator": "PM10", "period_years": 10, "to_year": 2024, "trend": "Not available (not enough data available)"}], site
        assert site["samples_in_range"] == 0 and site["samples"] == [] and site["latitude"] is None, site
        assert any("no samples from this site" in w for w in data["meta"]["warnings"]), data["meta"]
    code, _, text = _run(cli, ["air", "--site", "LAWA-999001"], add)
    assert code == 0 and "[LAWA-999001] no samples\n" in text and "10 years to 2024: Not available" in text, text
    # A sampled site is still listed once, and an unknown one is still an error.
    assert len(_run(cli, ["air", "--site", "timaru", "--json"], add)[1]["results"]) == 1
    assert _run(cli, ["air", "--site", "LAWA-999002", "--json"], add)[0] == 2


def test_a_partly_sampled_search_says_which() -> None:
    cli = _load_cli()
    code, data, _ = _run(cli, ["groundwater", "--site", "LAWA-102083", "--indicator", "nitrogen", "--samples", "2", "--json"])
    assert code == 0 and {s["indicator"] for s in data["results"][0]["samples"]} == {"Nitrate nitrogen"}, data
    assert any("no individual samples of Ammoniacal nitrogen" in w for w in data["meta"]["warnings"]), data["meta"]


def test_follow_up_swimming_tests_are_listed() -> None:
    cli = _load_cli()
    day = ["swim-history", "--site", "EBOP-10040", "--from", "2021-12-16", "--to", "2021-12-16", "--samples", "5"]
    code, data, _ = _run(cli, [*day, "--json"])
    site = data["results"][0]
    assert code == 0 and site["samples_in_range"] == len(site["samples"]) == 1 and site["samples"][0]["sample_type"] == "Non-routine", site
    assert site["non_routine_left_out"] == 1 and site["by_season"] == [], site
    code, data, _ = _run(cli, [*day, "--result", "red", "--json"])
    assert data["results"][0]["samples"] == [] and data["results"][0]["samples_with_that_result"] == 0, data
    assert any("--result only chooses" in w for w in data["meta"]["warnings"]), data["meta"]


def test_two_rows_that_read_the_same_are_both_given() -> None:
    cli = _load_cli()
    book = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "workbooks.json").read_text())["swim-history"]["MonitoringData 2020-26"]
    column = book[0].index("SampleDate")
    newest = max((row for row in book[1:] if row[3] == "EBOP-10040"), key=lambda row: float(row[column]))
    code, data, _ = _run(cli, ["swim-history", "--site", "EBOP-10040", "--samples", "99", "--json"], lambda d: d["swim-history"]["MonitoringData 2020-26"].append(list(newest)))
    site = data["results"][0]
    day = site["last_sample"]
    assert code == 0 and len(site["latest"]) == sum(s["sampled"] == day for s in site["samples"]) >= 2, site
    assert any("more than one result for the latest day" in w for w in data["meta"]["warnings"]), data["meta"]


def test_samples_stay_under_the_estuary_they_are_filed_under() -> None:
    cli = _load_cli()

    def change(data):
        sheet = data["estuaries"]["Data"]
        for row in sheet[1:]:
            if row[2] == "LAWA-103224" and row[8] == "Copper":
                row[4] = "Example Harbour (Upper)"

    code, data, _ = _run(cli, ["estuaries", "--site", "LAWA-103224", "--samples", "50", "--json"], change)
    sites = {site["estuary"]: site for site in data["results"]}
    assert code == 0 and set(sites) == {"Tāmaki Estuary", "Example Harbour (Upper)"}, data
    assert {s["indicator"] for s in sites["Example Harbour (Upper)"]["samples"]} == {"Copper"}, sites
    assert "Copper" not in {s["indicator"] for s in sites["Tāmaki Estuary"]["samples"]}, sites
    # Either name finds its own samples, and says where the rest are.
    for wanted, copper in (("example harbour", True), ("tamaki benghazi", False)):
        code, data, _ = _run(cli, ["estuaries", "--site", wanted, "--samples", "50", "--json"], change)
        assert code == 0 and len(data["results"]) == 1, data
        assert ({s["indicator"] for s in data["results"][0]["samples"]} == {"Copper"}) is copper, data
        assert any("also lists this site id as" in w for w in data["meta"]["warnings"]), data["meta"]


def test_workbook_cache_is_published_safely() -> None:
    """Regression: a second run removed the finished file before replacing it, so a third could read an empty one."""
    cli = _load_cli()
    sheets = json.loads((FIXTURES / "workbooks.json").read_text(encoding="utf-8"))["air"]
    with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
        folder = cli.workbooks.cache_dir()
        folder.mkdir()
        old, other = folder / "air__old.v3.sqlite", folder / "lakes__x.v3.sqlite"
        for path in (old, other):
            path.touch()
            os.utime(path, (0, 0))
        published, removed = [], []
        unlink = Path.unlink

        def fetch(url, _accept):
            if url.endswith("/download-data"):
                return f'<a href="/media/abc/{FILES["air"]}">Download</a>'.encode()
            if not published:  # another run finishes while this one is still downloading
                published.append(True)
                cli.workbooks.open_dataset("air").close()
            return _xlsx(sheets)

        def note(path, missing_ok=False):
            removed.append(path.name)
            unlink(path, missing_ok=missing_ok)

        with mock.patch.object(cli.workbooks, "_fetch", side_effect=fetch), mock.patch.object(Path, "unlink", note):
            db = cli.workbooks.open_dataset("air")
        assert db.execute("SELECT COUNT(*) FROM samples").fetchone()[0] > 0
        db.close()
        assert not removed and old.exists() and other.exists(), removed


def test_overlapping_editions_do_not_remove_each_other() -> None:
    """Regression: a run holding an old link deleted the newer edition another run was about to open."""
    cli = _load_cli()
    sheets = json.loads((FIXTURES / "workbooks.json").read_text(encoding="utf-8"))["air"]
    edition, connect, inner = ["new"], cli.workbooks.sqlite3.connect, []

    def fetch(url, _accept):
        if url.endswith("/download-data"):
            return f'<a href="/media/{edition[0]}/{FILES["air"]}">Download</a>'.encode()
        return _xlsx(sheets)

    def pause(target, **options):
        if options.get("uri") and "new" in target and not inner:  # published but not open yet: the older run now finishes
            inner.append(True)
            edition[0] = "old"
            cli.workbooks.open_dataset("air").close()
        return connect(target, **options)

    with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}), \
            mock.patch.object(cli.workbooks, "_fetch", side_effect=fetch), mock.patch.object(cli.workbooks.sqlite3, "connect", pause):
        db = cli.workbooks.open_dataset("air")
        assert inner and "/media/new/" in db.execute("SELECT url FROM about").fetchone()[0]
        db.close()


def test_an_edition_kept_for_months_survives_another_run() -> None:
    """Regression: a file built long ago but still current was deleted just before it was opened."""
    cli = _load_cli()
    sheets = json.loads((FIXTURES / "workbooks.json").read_text(encoding="utf-8"))["air"]
    edition, connect, inner = ["old"], cli.workbooks.sqlite3.connect, []

    def fetch(url, _accept):
        if url.endswith("/download-data"):
            return f'<a href="/media/{edition[0]}/{FILES["air"]}">Download</a>'.encode()
        return _xlsx(sheets)

    def pause(target, **options):
        if options.get("uri") and "old" in target and inner == ["ready"]:  # found in the cache, not open yet: LAWA publishes
            inner.append("replaced")
            edition[0] = "new"
            cli.workbooks.open_dataset("air").close()
        return connect(target, **options)

    with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}), \
            mock.patch.object(cli.workbooks, "_fetch", side_effect=fetch), mock.patch.object(cli.workbooks.sqlite3, "connect", pause):
        cli.workbooks.open_dataset("air").close()
        for path in cli.workbooks.cache_dir().glob("*.sqlite"):
            os.utime(path, (0, 0))
        inner.append("ready")
        db = cli.workbooks.open_dataset("air")
        assert "replaced" in inner and "/media/old/" in db.execute("SELECT url FROM about").fetchone()[0]
        db.close()


def test_a_damaged_saved_copy_is_replaced() -> None:
    """Regression: a saved copy cut short by a crash or full disk ended every later run in a traceback."""
    cli = _load_cli()
    sheets = json.loads((FIXTURES / "workbooks.json").read_text(encoding="utf-8"))["air"]
    downloads = []

    def fetch(url, _accept):
        if url.endswith("/download-data"):
            return f'<a href="/media/abc/{FILES["air"]}">Download</a>'.encode()
        downloads.append(url)
        return _xlsx(sheets)

    def ask() -> tuple[int, dict]:
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["cli.py", "air", "--site", "timaru", "--json"]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                cli.main()
                code = 0
            except SystemExit as exc:
                code = int(exc.code or 0)
        return code, json.loads(out.getvalue())

    build = cli.workbooks.build
    with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}), mock.patch.object(cli.workbooks, "_fetch", side_effect=fetch):
        good = ask()[1]["results"]
        saved = next(cli.workbooks.cache_dir().glob("air__*.sqlite"))
        whole = saved.read_bytes()
        for damaged in (whole[:4096], b"", b"not a database" * 500, whole[: len(whole) // 2]):
            saved.write_bytes(damaged)
            downloads.clear()
            code, data = ask()
            assert (code, data["results"], len(downloads)) == (0, good, 1), (len(damaged), code, data)
            assert ask()[0] == 0 and len(downloads) == 1, "the new copy is kept"

        def cut(dataset, workbook, target, *rest):
            build(dataset, workbook, target, *rest)
            target.write_bytes(target.read_bytes()[:4096])

        saved.write_bytes(b"")
        with mock.patch.object(cli.workbooks, "build", cut):  # still damaged: say so, once
            downloads.clear()
            code, data = ask()
        assert code == 5 and len(downloads) == 1 and "cannot be read, even after" in data["error"]["message"], data


def test_workbook_commands_fail_closed() -> None:
    cli = _load_cli()

    def rename(data):
        data["air"]["Monitoring dataset"][0][-1] = "Concentration"

    def drop_sheet(data):
        del data["lakes"]["Trend"]

    def empty(data):
        del data["air"]["Monitoring dataset"][1:]

    def text_date(data):
        data["air"]["Monitoring dataset"][1][10] = "last week"

    def new_result(data):
        rows = data["swim-history"]["MonitoringData 2020-26"]
        rows[1][rows[0].index("SwimmingIconResult")] = "purple"

    cases = (
        (["air", "--site", "timaru"], rename, 6),
        (["lakes", "--site", "rotorua"], drop_sheet, 6),
        (["air", "--site", "timaru"], empty, 6),
        (["air", "--site", "timaru"], text_date, 6),
        (["swim-history", "--site", "hikuwai"], new_result, 6),
        (["air"], None, 2),
        (["air", "--site", "atlantis"], None, 2),
        (["air", "--region", "Atlantis"], None, 2),
        (["air", "--site", "timaru", "--indicator", "ozone"], None, 2),
        (["air", "--site", "timaru", "--from", "yesterday"], None, 2),
        (["air", "--site", "timaru", "--from", "2016-01-03", "--to", "2016-01-01"], None, 2),
        (["swim-history", "--region", "Auckland"], None, 2),
    )
    for argv, change, expected in cases:
        code, data, _ = _run(cli, [*argv, "--json"], change)
        assert code == expected and data["error"]["code"] == expected and data["results"] == [], (argv, code, data)
    assert "Auckland Council data are not in this file" in data["error"]["message"]
    code, data, _ = _run(cli, ["air", "--site", "timaru", "--json"], page="<html>moved</html>")
    assert code == 6, data
    # Regression: damaged data inside an intact ZIP crashed with zlib.error.
    def damaged(sheets: dict) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(whole(sheets))) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
            for name in source.namelist():
                target.writestr(name, source.read(name))
            offsets = [target.getinfo(name).header_offset + 30 + len(name) for name in source.namelist() if name.startswith("xl/worksheets/")]
        broken = bytearray(out.getvalue())
        for offset in offsets:
            broken[offset] = 0xFF
        return bytes(broken)

    whole = _xlsx
    with mock.patch.dict(globals(), {"_xlsx": damaged}):
        code, data, _ = _run(cli, ["air", "--site", "timaru", "--json"])
    assert code == 6 and "could not be read" in data["error"]["message"], data
    # Regression: a full disk while saving ended in a traceback.
    import pathlib
    import sqlite3
    for owner, name, fault in ((pathlib.Path, "write_bytes", OSError(28, "No space left on device")),
                               (cli.workbooks, "build", sqlite3.OperationalError("database or disk is full"))):
        with mock.patch.object(owner, name, side_effect=fault):
            code, data, _ = _run(cli, ["air", "--site", "timaru", "--json"])
        assert code == 5 and "could not be saved" in data["error"]["message"], data
    # Regression: a cache folder that can't be searched ended in a traceback.
    real = pathlib.Path.exists

    def closed(path, *args, **kwargs):
        if path.name.endswith(".sqlite"):
            raise PermissionError(13, "Permission denied")
        return real(path, *args, **kwargs)

    with mock.patch.object(pathlib.Path, "exists", closed):
        code, data, _ = _run(cli, ["air", "--site", "timaru", "--json"])
    assert code == 5 and "cannot use the cache folder" in data["error"]["message"], data
    # A date range with no samples must say so.
    code, data, _ = _run(cli, ["air", "--site", "timaru", "--from", "2030-01-01", "--json"])
    assert code == 0 and data["results"][0]["samples_in_range"] == 0 and any("no samples match" in w for w in data["meta"]["warnings"]), data

    with mock.patch.object(cli.workbooks.nzfetch, "fetch_bytes", side_effect=cli.workbooks.nzfetch.Blocked("HTTP 403")):
        try:
            cli.workbooks._fetch(cli.workbooks.DOWNLOAD_PAGE, "text/html")
            raise AssertionError("a blocked download did not fail")
        except cli.workbooks.WorkbookError as exc:
            assert exc.code == 4


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_card_parser_multi_p_and_state_reset()
    test_commands_fail_closed_on_unexpected_json_shapes()
    test_workbook_commands()
    test_a_sample_without_a_figure_is_not_a_measurement()
    test_a_day_with_two_readings_is_one_day()
    test_every_result_on_the_latest_day_is_given()
    test_lake_text_keeps_every_result_of_the_latest_day_and_every_year()
    test_samples_stay_under_the_estuary_they_are_filed_under()
    test_summary_figures_are_found_and_dated()
    test_two_rows_that_read_the_same_are_both_given()
    test_blank_periods_and_mixed_time_zones()
    test_an_air_site_with_only_a_trend_is_not_missing()
    test_a_partly_sampled_search_says_which()
    test_follow_up_swimming_tests_are_listed()
    test_workbook_cache_is_published_safely()
    test_overlapping_editions_do_not_remove_each_other()
    test_an_edition_kept_for_months_survives_another_run()
    test_a_damaged_saved_copy_is_replaced()
    test_workbook_commands_fail_closed()
    print("[PASS] contract lawa-nz CardParser state reset and schema fail-closed")
    raise SystemExit(0)
