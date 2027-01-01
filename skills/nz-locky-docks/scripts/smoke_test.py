"""Public directory and spatial coverage checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = f'''const SHEET_ID = "{cli.SHEET}";
const SHEET_GID = "{cli.TAB}";
"/gviz/tq?tqx=out:csv&gid="
fetch(CSV_URL)
</html>'''


def invoke(*args, code=0, source=PAGE, body=None, count=None):
    if body is None:
        body = (FIXTURES / "locations.csv").read_text(encoding="utf-8")
    if count is None:
        count = (FIXTURES / "count.csv").read_text(encoding="utf-8")
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[source, body, count]), \
            patch.object(cli.time, "sleep"), redirect_stdout(out):
        assert cli.main(list(args)) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    full = invoke("--json")
    m, rows = full["meta"], full["results"]
    assert m["returned"] == m["total"] == len(rows) == 3 and m["partial"] and m["paging_complete"]
    assert m["missing_points"] == ["Beach Dock"] and m["directory_date"] is None
    assert rows[-1]["latitude"] is None and rows[0]["address"] == "5 Market Street, Test"
    assert invoke("--search", "market", "--json")["results"] == rows[:2]
    assert invoke("--region", "Whangarei", "--json")["results"] == rows[1:]
    assert invoke("--search", "absent", "--json")["meta"]["no_match"]
    for fmt in (("--format", "json"), ("--format=json",)):
        assert invoke(*fmt, "--search", "beach")["results"] == rows[-1:]
        invoke(*fmt, "--region", "unknown", code=2)
    geo = invoke("--format", "geojson")
    assert geo["type"] == "FeatureCollection" and geo["features"][-1]["geometry"] is None
    assert geo["features"][0]["geometry"]["coordinates"] == [174.75, -36.85]
    geo = invoke("--bbox", "174.75,-36.85,175,-36.3", "--format=geojson")
    assert geo["meta"]["partial"] and geo["meta"]["returned"] == 1
    assert geo["features"][0]["properties"] == rows[0]
    invoke("--bbox", "0,0,1,1", "--json", code=6)
    assert invoke("--bbox", "0,0,1,1", "--region", "Auckland", "--json")["meta"]["no_match"]
    for args in (("--region", "unknown"), ("--search", " "), ("--bbox", "1,2,-1,3"), ("--bbox", "1,2,nan,4")):
        invoke(*args, "--format", "geojson", code=2)
    sample = (FIXTURES / "locations.csv").read_text(encoding="utf-8")
    invoke("--json", "--search", "Sample Road", body=sample.replace("3 Sample Road", ""), code=6)
    damaged = sample.replace('174.4","3 Sample Road', '","')
    result = invoke("--json", body=damaged)
    assert result["results"] == rows[:2] and result["meta"]["partial"]
    assert result["meta"]["skipped_count"] == 1 and "Beach Dock" in result["meta"]["skipped"][0]
    missing_header = sample.replace('"LD Site Name (short text)","","","Street Address (short text)"', '')
    unknown = invoke("--json", body=missing_header, count='"count Auckland LD Site Name (short text)"\n"4"')
    assert unknown["meta"]["partial"] and unknown["results"][1]["region"] is None
    invoke("--json", code=6, body=sample.replace('"LD Site Name (short text)"', '"changed"'))
    for bad in ("", sample.rsplit("\n", 2)[0], sample.replace("Latitude", "Longitude"),
                sample.replace("LD Site Name", "Site"), sample + '"broken'):
        invoke("--json", code=6, body=bad)
    invoke("--json", code=6, source=PAGE.replace(cli.SHEET, "other"))
    invoke("--json", code=6, count="unavailable")
    bad = invoke("--json", body=sample.replace("174.75", "NaN"))
    assert bad["results"][0]["longitude"] is None and len(bad["meta"]["missing_points"]) == 2
    bad = invoke("--json", body=sample.replace("Market Library", "�", 1))
    assert bad["results"] == rows[1:] and bad["meta"]["skipped_count"] == 1
    invoke("--json", source=cli.nzfetch.Blocked("403"), code=4)
    invoke("--json", body=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("--json", count=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture region boundaries, points, count reconciliation and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert "error" not in data and not data["meta"]["skipped"], data.get("error")
    print("[PASS] live", len(data["results"]), "sites, missing points", len(data["meta"]["missing_points"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
