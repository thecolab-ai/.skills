#!/usr/bin/env python3
"""Offline CLI contract and location directory tests."""
from pathlib import Path
from unittest.mock import patch

from smoke_test import PAGE, FIXTURES, check_fixtures
from contract_test import run_contract_test


# Search ignores source typography, including embedded entities.
import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty_listing():
    import io
    import json
    from contextlib import redirect_stdout
    folder = Path(__file__).resolve().parents[1] / "tests/fixtures"
    header = (folder / "empty.csv").read_text()
    count = (folder / "count.csv").read_text()
    summary = (folder / "empty-count.csv").read_text()
    confirmation = (folder / "empty-count.jsonp").read_text()
    empty = (header, summary, confirmation)

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch", return_value=source), redirect_stdout(output):
            code = cli.main([] + options)
        return code, output.getvalue()

    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No sites listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No sites listed" in text
    damaged = (folder / "locations.csv").read_text().replace("Market Library", "�", 1)
    assert invoke((damaged, count), ["--search", "5 Market Street", "--json"])[0] == 6
    assert invoke((header, count), ["--json"])[0] == 6
    for bad in (None, "", "maintenance", confirmation[:-4], confirmation.replace('"ok"', '"error"'),
                confirmation.replace('"rows":[]', '"rows":[{}]'), confirmation.replace("count-A", "count-B")):
        assert invoke((header, summary, bad), ["--json"])[0] == 6
    assert invoke((header[1:], summary, confirmation), ["--json"])[0] == 6
    # The original explicit count remains sufficient when both files agree.
    zero = count.replace('"5"', '"0"')
    assert invoke((header, zero), ["--json"])[0] == 0
    sample = (folder / "locations.csv").read_text()
    assert invoke((sample, zero), ["--json"])[0] == 6
    lost_heading = sample.replace('"LD Site Name (short text)","","","Street Address (short text)"', '')
    code, raw = invoke((lost_heading, count.replace('"5"', '"4"')), ["--region", "Whangarei", "--json"])
    meta = json.loads(raw)["meta"]
    assert code == 6 and meta["partial"] and "Whangārei" in meta["skipped"][0]
    incomplete = (sample.replace("3 Sample Road", ""), count)
    code, raw = invoke(incomplete, ["--search", "Market", "--json"])
    meta = json.loads(raw)["meta"]
    assert code == 0 and meta["partial"] and meta["missing_addresses"] == ["Beach Dock"]
    code, raw = invoke(incomplete, ["--search", "absent", "--json"])
    meta = json.loads(raw)["meta"]
    assert code == 6 and meta["partial"] and not meta["no_match"]
    assert invoke(incomplete, ["--search", "absent", "--bbox", "0,0,1,1", "--json"])[0] == 6
    outside = (incomplete[0].replace('"Beach Dock",""', '"Beach Dock","-35.71"'), count)
    assert invoke(outside, ["--search", "absent", "--bbox", "0,0,1,1", "--json"])[0] == 0


def check_redirects():
    equivalent = cli.COUNT.replace("%20", "+").replace("out:csv", "out%3Acsv")
    for final, code in ((equivalent, 0), (cli.CSV, 6), (equivalent + "&gid=9", 6)):
        replies = [(PAGE.encode(), "text/html", cli.SOURCE + "/"),
                   ((FIXTURES / "empty.csv").read_bytes(), "text/csv", cli.CSV),
                   ((FIXTURES / "empty-count.csv").read_bytes(), "text/csv", final),
                   ((FIXTURES / "empty-count.jsonp").read_bytes(), "", cli.COUNT.replace("out:csv", "out:json"))]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), patch.object(cli.time, "sleep"):
            data = cli.lookup([])
            assert data.get("error", {}).get("code", 0) == code
            assert not data["results"]


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
