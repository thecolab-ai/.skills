#!/usr/bin/env python3
"""Exercise the schedule and export as one matched pair."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/moves.csv").read_text(encoding="utf-8")
STAMP = "1798023309"
NOW = datetime.fromtimestamp(int(STAMP), timezone.utc)
LINK = cli.PREFIX + STAMP + ".csv"


def page(sample):
    blocks = []
    for i, row in enumerate(sample.splitlines()):
        tag = "td" if i else "th"
        cells = "".join(f"<{tag}>{v}</{tag}>" for v in row.split(","))
        blocks.append(f"<tr>{cells}</tr>")
    return (f'<html><a href="{LINK}">CSV</a><table id="schedule-table">'
            + "".join(blocks) + "</table></html>")


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    document = page(SAMPLE)
    export = (b"\xef\xbb\xbf" + SAMPLE.encode(), "text/csv", LINK)
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=document) as fetch, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=export) as download:
        clock.now.return_value = NOW
        for args in (("--date", "2026-02-29"), ("--vessel", " "), ("--move", "unknown")):
            assert invoke(*args)[0] == 2 and not fetch.called
        code, result = invoke("--date", "2027-01-01", "--vessel", "ONE", "--move", "shift")
        meta = result["meta"]
        assert not code and meta["returned"] == 1 and meta["total"] == 3 and meta["paging_complete"]
        assert meta["csv_url"] == LINK and meta["latest_data"] == "2027-01-01"
        row, = result["results"]
        assert row["move"] == "Shift" and row["time"] == "06:00" and row["berth"] == "Second"
        assert invoke("--vessel", "missing")[0] == 2
        for bad in ("", document[:-10], document * 2, document.replace("www.portotago.co.nz", "invalid"),
                    document.replace(STAMP, "1797000000"), document.replace(STAMP, "1898023309"),
                    document.replace("<html>", '<html><a rel="next">'), document.replace("Second", "Other")):
            fetch.return_value = bad
            assert invoke()[0] == 6
        for imo in ("", "TBC", "1234"):
            sample = SAMPLE.replace("1234567", imo).replace("First", "").replace("08:15", "8:15")
            fetch.return_value = page(sample).replace("<td>", '<td class="data"><b>').replace("</td>", "</b></td>")
            download.return_value = (sample.encode(), "text/csv", LINK)
            code, data = invoke()
            assert not code and len(data["results"]) == 3
            first = data["results"][0]
            assert first["imo"] is None and first["berth"] is None and first["time"] == "08:15"
        for odd in (SAMPLE.replace("08:15", "25:00"), SAMPLE.replace("Shift", "Other"),
                    SAMPLE + SAMPLE.splitlines()[1]):
            fetch.return_value = page(odd)
            download.return_value = (odd.encode(), "text/csv", LINK)
            code, data = invoke()
            assert not code and data["meta"]["partial"] and "Skipped" in data["meta"]["note"]
        for bad in (SAMPLE.replace("Time", "ETA"), SAMPLE.replace("CRUISE", "unknown"),
                    SAMPLE.splitlines()[0] + "\n",
                    SAMPLE.replace("Dec 26", "Dec 24").replace("Jan 27", "Jan 25")):
            fetch.return_value = page(bad)
            download.return_value = (bad.encode(), "text/csv", LINK)
            assert invoke()[0] == 6
        fetch.return_value = document
        for bad in ((b"", "text/csv", LINK), (export[0], "text/csv", cli.URL),
                    (export[0].split(b"Shift")[0], "text/csv", LINK)):
            download.return_value = bad
            assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            download.side_effect = exc
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: dates, movements, export checks and failures")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["total"] == len(data["results"]) > 0
    print("[PASS] live cruise schedule and CSV agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
