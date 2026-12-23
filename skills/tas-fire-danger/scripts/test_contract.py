#!/usr/bin/env python3
"""Build a synthetic statewide product from two example periods."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, datetime, fixture_checks
from contract_test import audit_skill


def expand():
    periods = deepcopy(SAMPLE)
    for i in (3, 4):
        period = dict(periods[-1], index=str(i))
        for key in ("startTime", "endTime"):
            stamp = datetime.fromisoformat(period[key].replace("Z", "+00:00")) + timedelta(days=1)
            period[key] = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
        periods.append(period)
    features = [{"type": "Feature", "properties": {
        "DIST_NAME": f"Test {i}", "AAC": f"TAS_FW{i:03d}", "DIST_NO": i,
        "SOURCE": "BOM", "STATE_CODE": "TAS", "FORECAST": periods,
    }} for i in range(1, 12)]
    product = {"type": "FeatureCollection", "features": features,
               "properties": {"issueTime": "2026-10-03T06:00:00Z"}}
    return "<html><script>window.forecastGeojson = " + json.dumps(product) + ";\n</script></html>"


def check(code, *args, html=None, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=html, side_effect=failure):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    html = expand()
    assert check(0, html=html)["meta"]["returned"] == 44
    match = check(0, "--district", "test 2", "--date", "2026-10-04", html=html)
    assert match["results"][0]["fire_danger"] == "No Rating" and match["meta"]["returned"] == 1
    check(2, "--district", "unknown", html=html)
    check(2, "--date", "2026-10-03", html=html)
    check(2, "--date", "2026-02-29", html=html)
    for bad in ("", "<html></html>", html[:-15], html.replace("fireDanger", "flag"),
                html.replace("Moderate", "Unknown"), html.replace("06:00:", "12:00:"),
                html.replace("03T06:", "01T06:"), html.replace("14:00:", "13:00:"),
                html.replace("TAS_FW001", "TAS_FW002"), html.replace("Test 1", "Test 2"),
                html.replace('"2"', '"1"'), html.replace("09", "NaN").replace('"9"', 'null'),
                html + html.replace("Moderate", "High"), html.replace('"features":', '"next":1,"features":')):
        check(6, html=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
