#!/usr/bin/env python3
"""Exercise both settings, then check one service live."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
HOSPITAL, OUTSIDE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE + "/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(code, *args, rows=HOSPITAL, final=None):
    def reply(url, **kwargs):
        return json.dumps(rows).encode(), "application/json", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(0, "h98765")
    meta = data["meta"]
    assert meta["latest_data"] == "2022-23" and meta["paging_complete"]
    assert meta["partial"] and meta["source_rows"] == 8 and meta["returned"] == 9
    assert len(meta["unknown"]) == 1 and not meta["skipped"]
    assert data["results"][0] == dict(area="Australia", median_fee_aud=321,
                                      median_out_of_pocket_aud=123, no_gap_percent=37)
    assert sum(r["no_gap_percent"] is None for r in data["results"]) == 1
    data = fixture(0, "Q98765", rows=OUTSIDE)
    assert not data["meta"]["partial"]
    assert data["results"][1] == dict(area="NSW", median_fee_aud=400,
                                      median_out_of_pocket_aud=123, bulk_billed_percent=37)


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture costs")
    code, data = invoke("H66")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert meta["service_id"] == "H66" and meta["total_areas"] == meta["returned"] == 9
        print("[PASS] live", meta["service"], meta["financial_year"], "source rows", meta["source_rows"],
              "areas with unknowns", len(meta["unknown"]), "skipped", meta["skipped_count"])
