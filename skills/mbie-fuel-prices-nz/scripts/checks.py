#!/usr/bin/env python3
"""Offline checks: the real CLI run against small trimmed source files."""
from __future__ import annotations

import io
import json
import pathlib
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import cli
import support

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def call(route, *argv: str) -> tuple[int, dict]:
    """Run a command with route(url) -> bytes in place of the network."""
    out = io.StringIO()
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert (code == 0) == ("error" not in data) and (code == 0 or data["results"] == []), data
    # The plain-text form must work, or fail, the same way.
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), \
            redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        assert cli.main(list(argv)) == code
    return code, data


def raises(error):
    def route(_url):
        raise error
    return route


def check_source_failures(*argv: str) -> None:
    """Blocked, missing, timed-out and web-page answers are errors, never an empty result."""
    fetch = support.nzfetch
    assert call(raises(fetch.Blocked("HTTP 403")), *argv)[0] == 4
    code, data = call(raises(fetch.RateLimited("HTTP 429", retry_after="60")), *argv)
    assert code == 4 and data["error"]["retry_after"] == "60"
    assert call(raises(fetch.FetchError("HTTP 404 from x")), *argv)[0] == 5
    assert call(raises(fetch.FetchError("network error: timed out")), *argv)[0] == 5
    assert call(lambda _: b"<html>maintenance</html>", *argv)[0] == 6
    assert call(lambda _: b"", *argv)[0] == 6


LIVE_PROBES = [(["latest"], 3), (["breakdown", "--date", "2008-07-20", "--fuel", "diesel"], 1), (["stocks"], 3)]
STOCK = "DATE,{},STOCK CATEGORY\n2026-12-06,30,In-country\n2026-12-06,1,On water within EEZ\n2026-12-06,2,On water outside EEZ\n" \
        "2026-12-13,26.5,In-country\n2026-12-13,0.7,On water within EEZ\n2026-12-13,22.4,On water outside EEZ\n"


def run() -> None:
    table = (FIXTURES / "weekly-table.csv").read_bytes()
    code, data = call(lambda _: table, "latest", "--fuel", "petrol")
    row = data["results"][0]
    assert code == 0 and (row["price"], row["importer_margin"], row["taxes_ets_gst_total"], row["taxes_ets_gst_percent"]) == (291.6, 34.8, 127.0, 43.5), row
    assert row["difference"] == 0 and row["status"] == "Provisional" and data["meta"]["latest_data"] == "2026-12-11"
    code, data = call(lambda _: table, "breakdown", "--date", "2008-07-20", "--fuel", "diesel")
    assert data["results"][0]["difference"] == 6.5 and "parts_note" in data["meta"], data
    assert "2008-07-18" in data["meta"]["date_note"]
    print("[PASS] price parts, tax share, and the gap in pre-2010 margins")

    assert call(lambda _: table, "breakdown", "--date", "1999-01-01")[0] == 2
    assert call(lambda _: table, "latest", "--fuel", "kerosene")[0] == 2
    assert call(lambda _: table, "history", "--fuel", "petrol", "--from", "2030-01-01")[0] == 2
    assert call(lambda _: table, "latest", "--fuel", "premium")[0] == 6, "a fuel with missing parts is not a zero"
    assert call(lambda _: table.replace(b'"Unit"', b'"Units"'), "latest")[0] == 6
    assert call(lambda _: table.replace(b"NZD c/L", b"NZD $/L"), "latest")[0] == 6
    assert call(lambda _: table.replace(b"77.254", b"7.254"), "latest", "--fuel", "petrol")[0] == 6
    assert call(lambda _: table.replace(b"291.62028546568", b""), "latest", "--fuel", "petrol")[0] == 6
    assert call(lambda _: table.rstrip()[: table.rstrip().rindex(b",")], "latest", "--fuel", "petrol")[0] == 6, "a file cut off part-way"
    end = table.rstrip().rindex(b",") + 1
    assert call(lambda _: table[:end] + b'"' + table[end:].strip().strip(b'"'), "latest", "--fuel", "petrol")[0] == 6, "a quote that is never closed"
    check_source_failures("latest")
    print("[PASS] unknown values, changed columns and failed downloads are errors")

    code, data = call(lambda _: table, "history", "--fuel", "diesel", "--by", "year")
    assert code == 0 and data["results"][0]["weeks"] == 1 and data["meta"]["complete"] is True

    def stock(url: str) -> bytes:
        return STOCK.format("PETROL" if "petrol" in url else "DIESEL" if "diesel" in url else "JET FUEL").encode()

    code, data = call(stock, "stocks")
    assert code == 0 and [r["total_days"] for r in data["results"]] == [49.6] * 3 and data["meta"]["latest_data"] == "2026-12-13", data
    assert len(call(stock, "stocks", "--fuel", "jet", "--from", "2026-12-01")[1]["results"]) == 2
    assert call(lambda u: stock(u).replace(b"In-country", b"Onshore"), "stocks")[0] == 6
    assert call(lambda u: stock(u).replace(b"2026-12-13,0.7,On water within EEZ\n", b""), "stocks")[0] == 6, "a missing part must not shrink the total"
    # Regression: a fuel whose file is a week behind dropped out of the answer without a word.
    def behind(url: str) -> bytes:
        return b"".join(line for line in stock(url).splitlines(True) if "jet" not in url or not line.startswith(b"2026-12-13"))

    code, data = call(behind, "stocks", "--from", "2026-12-13")
    assert code == 0 and len(data["results"]) == 2 and data["meta"]["complete"] is False and "no jet figures for 1 week" in data["meta"]["warnings"][0], data
    code, data = call(behind, "stocks")
    assert len(data["results"]) == 3 and data["meta"]["complete"] is False and "row here is for 2026-12-06" in data["meta"]["warnings"][0], data
    code, data = call(stock, "stocks", "--from", "2026-12-06")
    assert data["meta"]["complete"] is True and "warnings" not in data["meta"], data
    assert "start on 2026-12-06" in call(stock, "stocks", "--from", "2020-01-01")[1]["meta"]["warnings"][0]
    for bounds, short in (((), False), (("--from", "2026-12-08"), False), (("--from", "1990-01-01"), True), (("--to", "2027-12-31"), True), (("--from", "2026-12-08", "--to", "2026-12-14"), False)):
        meta = call(lambda _: table, "history", "--fuel", "petrol", *bounds)[1]["meta"]
        assert ("warnings" in meta, meta["complete"]) == (short, not short), (bounds, meta)
    # Regression: a fuel without a midweek figure, which only some weeks have, was called a week short.
    def midweek(url: str) -> bytes:
        return stock(url) if "petrol" in url else stock(url) + b"".join(
            line.replace(b"2026-12-13", b"2026-12-09") for line in stock(url).splitlines(True) if line.startswith(b"2026-12-13"))

    data = call(midweek, "stocks", "--from", "2026-12-06")[1]
    assert len(data["results"]) == 8 and data["meta"]["complete"] is True and "warnings" not in data["meta"], data
    # When the midweek figure is the newest, the older petrol row is pointed out but nothing is missing.
    def newer(url: str) -> bytes:
        return midweek(url).replace(b"2026-12-09", b"2026-12-16")

    data = call(newer, "stocks")[1]
    assert data["meta"]["complete"] is True and "newest petrol figures are for 2026-12-13" in data["meta"]["warnings"][0], data
    data = call(newer, "stocks", "--from", "2026-12-15")[1]
    assert data["meta"]["complete"] is False and "petrol is not in the answer" in data["meta"]["warnings"][0], data
    # Regression: extra midweek figures hid a weekly one that was missing, in the middle or at the end.
    sundays = {"2026-11-29", "2026-12-06", "2026-12-13", "2026-12-20"}
    extras = {"2026-12-09", "2026-12-16"}
    for dates, every, missing in ((sundays | extras, sundays | extras, []), (sundays | extras - {"2026-12-13"}, sundays | extras, []),
                                  ((sundays | extras) - {"2026-12-13"}, sundays | extras, ["2026-12-13"]),
                                  ((sundays | extras) - {"2026-12-20"}, sundays | extras, ["2026-12-20"]),
                                  (sundays - {"2026-12-13"}, sundays - {"2026-12-13"}, ["2026-12-13"]),
                                  ((sundays - {"2026-12-20"}) | {"2026-12-21"}, sundays, []), ({"2026-12-13"}, sundays, ["2026-12-20"]),
                                  # The newest week is dated two days early in the files that have it.
                                  ({"2026-12-06"}, {"2026-11-29", "2026-12-06", "2026-12-11"}, ["2026-12-13"]), ({"2026-12-06", "2026-12-11"}, {"2026-11-29", "2026-12-06", "2026-12-11"}, [])):
        assert cli.weeks_absent(dates, every) == missing, (sorted(dates), cli.weeks_absent(dates, every))
    # Regression: asked for one fuel alone, a file that is a week behind looked up to date.
    for extra in ((), ("--from", "2026-12-06")):
        data = call(behind, "stocks", "--fuel", "jet", *extra)[1]
        assert {r["fuel"] for r in data["results"]} == {"jet"} and data["meta"]["complete"] is False and "about 2026-12-13" in data["meta"]["warnings"][0], data

    def alone(url: str) -> bytes:
        if "jet" not in url:
            raise support.nzfetch.FetchError("HTTP 503 from x")
        return stock(url)

    data = call(alone, "stocks", "--fuel", "jet")[1]
    assert len(data["results"]) == 1 and data["meta"]["complete"] is None and "petrol and diesel stock file could not be read" in data["meta"]["warnings"][0], data
    # Regression: the missing week was dated a day late by the other files, after --from, but judged by its usual date before it.
    def late(url: str) -> bytes:
        return stock(url).replace(b"2026-12-13", b"2026-12-16" if "jet" in url else b"2026-12-14")

    for start, whole in (("2026-12-14", False), ("2026-12-15", True)):
        for extra in ((), ("--fuel", "jet")):
            data = call(late, "stocks", "--from", start, *extra)[1]
            assert any("no jet figures" in w for w in data["meta"].get("warnings", [])) is not whole and (extra == () or data["meta"]["complete"] is whole), (start, extra, data)

    # Regression: a file with headings and no dates crashed, or passed as checked.
    def hollow(url: str) -> bytes:
        return b"DATE,PETROL,STOCK CATEGORY\n,,\n" if "petrol" in url else stock(url)

    assert call(hollow, "stocks", "--fuel", "petrol")[0] == call(hollow, "stocks")[0] == 6
    data = call(hollow, "stocks", "--fuel", "jet")[1]
    assert data["meta"]["complete"] is None and "petrol stock file could not be read" in data["meta"]["warnings"][0], data

    # Regression: a newer midweek row hid the missing week just before it.
    def leap(url: str) -> bytes:
        return newer(url) if "jet" not in url else stock(url).replace(b"2026-12-13", b"2026-12-16")

    data = call(leap, "stocks")[1]
    assert data["meta"]["complete"] is False and any("no jet figures" in w and "about 2026-12-13" in w for w in data["meta"]["warnings"]), data
    # Regression: a week the source skipped was left out without a word.
    def skipped(url: str) -> bytes:
        return stock(url).replace(b"2026-12-13", b"2026-12-20")

    for extra in ((), ("--fuel", "jet")):
        code, data = call(skipped, "stocks", "--from", "2026-12-06", *extra)
        assert code == 0 and data["meta"]["complete"] is False and "about 2026-12-13" in data["meta"]["warnings"][0], data
    assert cli.skipped_weeks(["2026-11-27", "2026-12-04", "2026-12-18"]) == ["2026-12-11"]
    assert cli.skipped_weeks(["2026-12-04", "2026-12-18"], "2026-12-12") == cli.skipped_weeks(["2026-12-02", "2026-12-06", "2026-12-13"]) == []
    week = b"".join(line for line in table.splitlines(True) if b"2026-12-11" in line)
    later = table.rstrip() + b"\n" + week.replace(b"2026-12-11", b"2026-12-25")
    code, data = call(lambda _: later, "history", "--fuel", "petrol", "--from", "2026-12-11")
    assert code == 0 and data["meta"]["complete"] is False and "2026-12-18" in data["meta"]["warnings"][0], data
    code, data = call(lambda _: later, "breakdown", "--fuel", "petrol", "--date", "2026-12-20")
    assert "no prices for the week of 2026-12-20" in data["meta"]["warnings"][0], data
    check_source_failures("stocks", "--fuel", "petrol")
    print("[PASS] stock totals need all three published parts")


if __name__ == "__main__":
    run()
