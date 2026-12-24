#!/usr/bin/env python3
"""Test annual reporting periods, CSV validation and spatial output offline."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import sample, fixtures


def check(code, network, *argv, data=None, failure=None, short=False):
    raw, catalogue = data or sample(network)
    item = catalogue["result"]["resources"][0]
    item["size"] = len(raw) + int(short)
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=catalogue, side_effect=failure), patch.object(
        cli.nzfetch, "fetch_bytes", return_value=(raw, "text/csv", item["url"])
    ), redirect_stdout(out):
        flags = [] if any(a.startswith("--format") for a in argv) else ["--json"]
        assert cli.main([network, *argv, *flags]) == code, out.getvalue()[:360]
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, "metro", "19854", "--format", "json")
    assert data["meta"]["total"] == 4 and data["meta"]["returned"] == 1
    assert data["meta"]["latest_data"] == "2025-06-30"
    assert data["results"][0]["daily_averages"]["Pax_PM_peak"] == 33650
    assert "3:00pm" in data["meta"]["definitions"]["Pax_PM_peak"]
    point = check(0, "regional", "Geelong", "--year", "2023-2024", "--format=geojson",
                  "--bbox", "144,-39,145,-38")["features"][0]
    assert point["geometry"]["coordinates"] == [144.354992, -38.144241]
    assert point["properties"]["daily_averages"] is None
    check(2, "metro", "unknown", "--format=json")
    check(2, "metro", "--year", "2016-2017")
    check(2, "regional", "--bbox", "0,0,1,1")
    check(2, "regional", "--bbox", "1,0,0,1")
    check(6, "metro", short=True)
    raw, data = sample("metro")
    for bad in (b"", raw.replace(b"Stop_ID", b"stop"), raw.replace(b"FY24-25", b"FY23-24"),
                raw.replace(b"19854", b"15351"), raw.replace(b"33650", b""), raw[:-10]):
        check(6, "metro", data=(bad, data))
    header = raw.split(b"\n")[0] + b"\n"
    for args in (("19854",), ("--format=geojson",)):
        empty = check(0, "metro", *args, data=(header, data))
        assert not empty.get("results") and not empty.get("features")
        assert "lists no stations" in empty["meta"]["warning"]
    check(6, "metro", data=(header, data), short=True)
    check(6, "metro", data=(raw, dict(data, error={"message": "Service unavailable"})))
    check(6, "metro", data=(raw, dict(data, result=dict(data["result"], num_resources=9))))
    for listed, code in ((0, 0), (1, 6), (None, 6)):
        nothing = dict(success=True, result=dict(data["result"], resources=[], num_resources=listed))
        for args in ([], ["--json"]):
            with patch.object(cli.nzfetch, "fetch_json", return_value=nothing), redirect_stdout(io.StringIO()) as out, \
                    redirect_stderr(io.StringIO()):
                assert cli.main(["regional", *args]) == 6  # not the regional catalogue
                nothing["result"]["name"] = nothing["result"]["name"].replace("metropolitan", "regional")
                out.truncate(0)
                assert cli.main(["regional", *args]) == code
            assert code or "No annual releases are listed" in out.getvalue()
            nothing["result"]["name"] = data["result"]["name"]
    resources = data["result"]["resources"]
    resources.append(resources[0])
    check(6, "metro", data=(raw, data))
    resources.pop()
    resources[0]["reporting_period_end"] = "2024-06-30"
    check(6, "metro", data=(raw, data))
    check(4, "regional", failure=cli.nzfetch.Blocked("403"))
    check(5, "metro", failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, "metro", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
