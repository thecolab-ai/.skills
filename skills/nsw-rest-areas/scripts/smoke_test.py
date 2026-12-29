#!/usr/bin/env python3
"""Exercise rest area filters and closed, blank and stale listings."""
import csv
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def run(code, *args, data=rows, error=None, size=None, catalogue=cli.CATALOGUE, download=None, resource=cli.RID,
        today=datetime(2026, 12, 23)):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=data[0] if data else rows[0], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(data)
    body = text.getvalue().encode("utf-8-sig")
    item = dict(id=cli.RID, name="NSW Rest Areas - CSV Format", format="CSV",
                url=f"https://{cli.HOST}/data/dataset/sample/resource/{resource}/download/sample.csv", size=size or len(body),
                last_modified="2026-12-07T04:10:24.870743")
    info = dict(success=True, result=dict(name="nsw-rest-areas", resources=[item]))
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=error or [
                (json.dumps(info).encode(), "application/json", catalogue),
                (body, "text/csv", download or item["url"])]):
        clock.now.return_value = today
        assert cli.main([*args] + ([] if "--format" in args else ["--json"])) == code, output.getvalue()
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not result["results"] and result["error"]["code"] == code
    return result


def exercise_fixtures():
    data = run(0, "--road", "Hume", "--vehicle", "heavy", "--facility", "disabled_toilet", "--limit", "1")
    assert data["meta"]["matched"] == 3 and data["meta"]["truncated"]
    assert data["results"][0]["site_status"] is None and data["results"][0]["toilets"] == 5
    assert run(0, "--name", "Binda")["results"][0]["toilets"] is None
    closed, = run(0, "--name", "Woolabrar", "--format", "json")["results"]
    assert closed["site_status"] == "Temporarily Closed" and closed["toilets"] == 0
    point, = run(0, "--bbox", "147.30,-35.74,147.32,-35.72", "--format", "geojson")["features"]
    assert point["geometry"]["coordinates"] == [147.3085, -35.7306]
    for args in (["--suburb", "missing"], ["--vehicle", "bike"], ["--format", "json", "--facility", "unknown"],
                 ["--bbox", "1,nan,3,4"], ["--name", "Woolabrar", "--facility", "toilets"]):
        run(2, *args)
    repeated = run(0, data=rows + rows[:1])
    assert repeated["meta"]["skipped_count"] == 2 and repeated["meta"]["listed"] == 4
    for bad in (rows[:1] * 2, [{}], [dict(rows[0], disabled_toilet="?")], [dict(rows[0], longitude="nan")]):
        run(6, data=bad)
    run(6, resource="21d2b7cc-1893-4e46-9a3e-3798fcc80d22")
    run(6, size=1)
    run(6, data=[])
    run(6, catalogue=cli.CATALOGUE.split("?")[0])
    run(6, catalogue=cli.CATALOGUE + "&id=another")
    run(6, download=f"https://{cli.HOST}/data/dataset/other.csv")
    run(0, catalogue=cli.CATALOGUE.replace("?id=", "/?id="))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    return run(0, today=datetime(2027, 6, 1))


def main():
    exercise_fixtures()
    print("[PASS] fixture directory validation, filters and partial records")
    try:
        args = cli.argparse.Namespace(road="Newell", name=None, suburb=None, lga=None, vehicle=None, facility=["toilets"],
                                      limit=10, bbox=None, format="json")
        result = cli.lookup(args)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert result["results"] and all(r["toilets"] > 0 for r in result["results"])
        print("[PASS] live Newell with toilets", result["meta"]["matched"])


if __name__ == "__main__":
    main()
