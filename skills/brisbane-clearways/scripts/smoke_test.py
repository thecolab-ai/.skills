#!/usr/bin/env python3
"""Check council export handling offline, then query one live bounding box."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
BOX = "152.9,-27.6,153.1,-27.4"


def exercise_fixtures():
    def run(sample=SAMPLE, code=0, box=BOX, fmt="json", error=None):
        out = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=error or sample):
            clock.now.return_value = datetime(2026, 12, 24, tzinfo=timezone.utc)
            assert cli.main(["--bbox", box, "--format=" + fmt]) == code, out.getvalue()[:300]
        data = json.loads(out.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and not data["results"]
        return data

    m = run()["meta"]
    assert m["unknown_hours_ids"] == ["56", "95", "452"] and m["partial"] and m["paging_complete"]
    assert m["returned"] == 5 and m["source_total"] == 6 and m["excluded_loading_zones"] == 1
    d = run(box="153.038,-27.446,153.039,-27.445", fmt="geojson")
    assert d["type"] == "FeatureCollection" and d["features"][0]["properties"]["objectid"] == "1"
    assert not d["meta"]["partial"]
    assert run(box="152.970,-27.499,152.971,-27.497")["results"][0]["objectid"] == "4"
    assert run(box="151,-27,152,-26")["meta"]["message"].startswith("No matching")
    assert cli.intersects([1, 0], [1, 2], (1, 1, 2, 2))
    assert not cli.intersects([0, 0], [2, 2], (0, 1, .5, 2))
    for field in ("objectid", "geo_shape", "category", "operational_time"):
        sample = deepcopy(SAMPLE)
        del sample[1][0][field]
        m = run(sample)["meta"]
        assert m["partial"] and (m["skipped_count"] == 1 if field != "operational_time" else "1" in m["unknown_hours_ids"])
    sample = deepcopy(SAMPLE)
    sample[1][0]["objectid"] = "4"
    assert run(sample)["meta"]["skipped_count"] == 2
    for year in ("2024", "2027"):
        sample = deepcopy(SAMPLE)
        sample[0]["metas"]["default"]["data_processed"] = year + "-12-19T00:00:00Z"
        if year == "2024":
            stale = run(sample)
        else:
            run(sample, 6)
    for bad in ([], SAMPLE[1][:-1], [None]*6, {"next": "page2"}):
        run([SAMPLE[0], bad], 6)
    run(code=2, box="0,0,nan,1")
    run(code=2, fmt="unknown")
    run(code=5, error=cli.nzfetch.FetchError("timeout"))
    run(code=4, error=cli.nzfetch.Blocked("403"))
    assert run(code=4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    return stale


if __name__ == "__main__":
    exercise_fixtures()
    print("[PASS] clearway fixtures")
    try:
        data = cli.lookup(cli.parse_bbox(BOX))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["results"] and data["meta"]["latest_data"]
        print("[PASS] clearways", data["meta"]["latest_data"], data["meta"]["returned"])
