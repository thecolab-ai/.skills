#!/usr/bin/env python3
"""Exercise split supply, partial records and live lookup."""
import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    index, data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    matches = cli.systems(index, "5173")
    assert len(matches) == 2 and matches == cli.systems(index, "aldinga beach")
    today = date(2026, 12, 23)
    records, end = cli.profiles(data, matches, today)
    assert end == "2026-11-30"
    assert [r["measurements"]["pH"]["average"] for r in records] == ["8.6", "7.5"]
    assert records[0]["measurements"]["Fluoride"] is None
    tds = dict(data[0], _Parameter="Total dissolved solids", Average_Value="1,558", Units="mg/L")
    extra = [tds, dict(data[0], _Parameter="Hardness - International", Average_Value="NA", Units="PPM or mg/L")]
    fields = cli.profiles(extra + data, matches, today)[0][0]["measurements"]
    assert fields["Total dissolved solids"]["average"] == "1,558"
    assert fields["Hardness - International"]["average"] is None
    for bad, day in ((data, date(2025, 1, 1)), ([], today),
                     (data[1:], today), (data[:-1], today), ([data[0]] + data, today),
                     ([dict(data[0], Units="")] + data[1:], today)):
        try:
            cli.profiles(bad, matches, day)
        except ValueError:
            continue
        raise AssertionError("Invalid data accepted")
    page = "past 12 months " + " ".join(f'"{cli.FILES}{name}-csv-to-json.json?v=1"' for name in ("suburb", "performance"))
    for source, code in (([], 6), (index[:-1], 6), (index, 2), (cli.nzfetch.Blocked("403"), 4),
                         (cli.nzfetch.RateLimited("429", retry_after="60"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page), patch.object(cli.nzfetch, "fetch_json", side_effect=[source]):
            result = cli.run(["Unknown"])
            assert result["error"]["code"] == code and not result["results"]
    none, nothing = [{"Towns_and_Suburbs": ""}], [{"Region_Name": ""}]
    # A blank closing record alone is a failed export, not proof that nothing is published.
    for suburbs, profile in ((none, nothing), (none, data), (index, nothing), (none, [])):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=[suburbs, profile]):
            result = cli.run(["Aldinga Beach"])
            assert result["error"]["code"] == 6 and not result["results"], result


def main():
    check_fixtures()
    print("[PASS] fixture supply profiles and failures")
    live = cli.run(["Coffin Bay"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", live["error"]["message"])
        return
    assert live["results"] and live["results"][0]["system"] == "Coffin Bay", live
    print("[PASS] live", live["meta"]["latest_data"], live["results"][0]["measurements"]["pH"])


if __name__ == "__main__":
    main()
