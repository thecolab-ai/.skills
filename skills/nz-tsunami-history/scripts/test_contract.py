#!/usr/bin/env python3
"""Exercise missing evidence, imprecise dates and partial archive searches."""
import csv
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())["text"]


def read(*args, payload=SAMPLE):
    with patch.object(cli, "fetch", side_effect=[payload]):
        return cli.run([*args, "--json"])


def fixtures():
    data = read("--year", "1800", "--place", "tEsT")
    assert data["meta"]["matches"] == 1 and data["meta"]["partial"]
    first, = data["results"]
    assert first["tsunami_observed"] is None and first["date_from"] == "1799"
    assert first["date_to"] == "1801" and first["date_notes"] == ["range uncertain"]
    result = read("--event", "401")
    assert result["meta"]["total_records"] == 3 and result["meta"]["latest_data"] == "2002-06-10"
    second, third = result["results"]
    assert second["tsunami_observed"] is False and second["validity"].startswith("Erroneous")
    assert second["gauge_peak_to_trough_m"]["lower"] == 0
    assert third["tsunami_observed"] is True and third["place"] == "Dummy, Inlet"
    assert third["date_from"] == "2002-06" and third["date_to"] is None
    metric = third["observational_peak_to_trough_m"]
    assert metric["lower"] == 0.3 and metric["upper"] is None and metric["certainty"].startswith("questionable")
    assert third["gauge_peak_to_trough_m"]["lower"] is None
    # The earlier trimmed archive has only the original 19 fields.
    original = io.StringIO()
    csv.writer(original).writerows(row[:19] for row in csv.reader(io.StringIO(SAMPLE)))
    legacy = read("--event", "401", payload=original.getvalue())
    assert [r["record_id"] for r in legacy["results"]] == ["1002", "1003"]
    assert "inundation" in legacy["meta"]["warning"].lower()
    for row, current in zip(legacy["results"], (second, third)):
        assert all(row[k] == v for k, v in current.items() if k not in cli.INUNDATION)
        assert all(not any(row[k].values()) for k in cli.INUNDATION)
    assert read("--record", "1003", "--event", "401")["results"] == [third]
    assert read("--record", "1003", "--event", "301")["error"]["code"] == 2
    assert "positive site record" in read("--record", "0")["error"]["message"]
    assert first["inundation_extent_m"]["lower"] is None
    assert second["height_at_inundation_limit_m"]["upper"] == "0, NOT OBSERVED"
    assert third["inundation_extent_m"] == dict(lower="100", upper=None, comment="rough estimate",
                                                 certainty="questionable/uncertain/range")
    assert third["inundation_height_above_msl_m"]["upper"] == "3-3.5"
    assert third["height_at_inundation_limit_m"]["certainty"] == "good"
    out = io.StringIO()
    with patch.object(cli, "fetch", return_value=SAMPLE), redirect_stdout(out):
        assert cli.main(["--record", "1003"]) == 0
    assert "above mean sea level (m) lower=2 upper=3-3.5" in out.getvalue()
    assert "horizontal extent of inundation (m) lower=100 upper=unknown" in out.getvalue()
    for broken in (SAMPLE.replace("100,,2,rough", "100,,9,rough"),
                   SAMPLE.replace("obs_extent_inundation_lower", "x")):
        damaged = read("--event", "401", payload=broken)
        assert [r["record_id"] for r in damaged["results"]] == ["1002", "1003"]
        kept = damaged["results"][1]
        assert kept["unavailable_measurements"] == ["inundation_extent_m"]
        assert not any(kept["inundation_extent_m"].values())
        assert kept["inundation_height_above_msl_m"] == third["inundation_height_above_msl_m"]
        assert kept["observational_peak_to_trough_m"] == metric
        assert "inundation" in damaged["meta"]["warning"].lower()
        out = io.StringIO()
        with patch.object(cli, "fetch", return_value=broken), redirect_stdout(out):
            assert cli.main(["--record", "1003"]) == 0
        assert "Maximum horizontal extent of inundation (m) unknown" in out.getvalue()


def hostile():
    for args in ([], ["--event", "-2"], ["--year", "19"], ["--place", "  "]):
        assert read(*args)["error"]["code"] == 2
    missing = read("--place", "missing")
    assert missing["error"]["code"] == 2 and missing["meta"]["total_records"] == 3
    for old, new in (("9/06/2002", "31/06/2002"), ("FALSE", "no"), ("FALSE", "False")):
        data = read("--event", "401", payload=SAMPLE.replace(old, new))
        assert data["meta"]["skipped"] == [{"position": 2, "record_id": "1002"}]
        assert len(data["results"]) == 1
    duplicate = read("--event", "401", payload=SAMPLE.replace("1002", "1003"))
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["error"]["code"] == 6
    for bad in ("", "denied", SAMPLE.replace("placename", "location"), SAMPLE.splitlines()[0],
                SAMPLE.rstrip() + '\n"unfinished'):
        assert read("--year", "2002", payload=bad)["error"]["code"] == 6
    assert read("--year", "2002", payload=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert read("--year", "2002", payload=cli.nzfetch.FetchError("503"))["error"]["code"] == 5
    limited = read("--year", "2002", payload=cli.nzfetch.RateLimited("429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    for text in (SAMPLE.splitlines(keepends=True)[0], "\n", SAMPLE.splitlines()[0] + "\r\n\r\n"):
        assert read("--year", "2002", payload=text)["error"]["code"] == 6
    for final, code in ((cli.URL, 0), (cli.URL + ".old", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/csv", final)):
            assert cli.run(["--year", "2002"]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_empty()
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
