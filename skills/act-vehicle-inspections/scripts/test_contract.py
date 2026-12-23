#!/usr/bin/env python3
"""Offline station directory CLI, spatial and failure tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, VIEW, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, sample=SAMPLE, view=VIEW, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_json", side_effect=[view, sample]
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args] if "--format" in args else [*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    district = invoke("--district", "weston creek", "--format", "json")
    assert district["meta"]["matched"] == 2 and district["meta"]["directory_total"] == 4
    assert district["meta"]["paging_complete"] and district["meta"]["latest_data"].endswith("Z")
    assert invoke("--match", "fisher")["results"][0]["name"] == "Car Mechanical Services"
    geo = invoke("--bbox", "149.17,-35.33,149.18,-35.32", "--format", "geojson")
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 1
    assert geo["features"][0]["geometry"]["coordinates"] == [149.175988942932, -35.323435038013]
    for args in ([], ["--district", "weston"], ["--match", " "], ["--match", "unknown"],
                 ["--bbox", "1,nan,3,4"], ["--match", "Fisher", "--district", "Majura"]):
        invoke(*args, expected=2)
    for data in ([], SAMPLE[:-1], SAMPLE + SAMPLE, [SAMPLE[1], *SAMPLE[1:]], {"next": 2}):
        invoke("--match", "Fisher", sample=data, expected=6)
    for key, bad in [("district", None), ("longitude", "nan"), ("latitude", "-35.2"),
                     ("location", {}), (":updated_at", "2099-12-22T14:30:38Z"), ("address", "")]:
        invoke("--match", "Fisher", sample=[{**SAMPLE[0], key: bad}, *SAMPLE[1:]], expected=6)
    for changes in ({"columns": []}, {"id": "other"}, {"rowsUpdatedAt": 1}, {"license": {}}):
        invoke("--match", "Fisher", view={**VIEW, **changes}, expected=6)
    invoke("--match", "Fisher", view=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("--match", "Fisher", sample=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("--match", "Fisher", sample=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
