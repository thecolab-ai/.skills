#!/usr/bin/env python3
"""Check the Kidney Health Australia directory extract and a live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(code, *args, rows=ROWS):
    with patch.object(cli, "fetch_page", return_value=rows):
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(0)
    meta = data["meta"]
    assert meta["latest_data"] is None and meta["warning"] and meta["paging_complete"]
    assert meta["partial"] and meta["total"] == meta["returned"] == 7
    assert len(meta["unknown"]) == 3 and not meta["skipped"] and data["results"][0]["phone"] is None
    cairns = fixture(0, "--name", "cairns hospital")["results"]
    assert [r["phone"] for r in cairns] == ["0742268540", "0742266669"]
    tiwi = fixture(0, "--suburb", "Tiwi", "--state", "nt")["results"]
    assert [r["postcode"] for r in tiwi] == ["0810", None] and tiwi[1]["address"].endswith("811")
    one = fixture(0, "--postcode", "0810", "--state", "NT")
    assert one["results"] == tiwi[:1] and one["meta"]["skipped_count"] == 1
    assert "Darwin Hospital Dialysis Unit" in one["meta"]["skipped"][0]
    private = fixture(0, "--type", "Private", "--postcode", "3002")
    assert not private["meta"]["partial"] and private["results"][0]["phone"] == "9075 2629"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture listings")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert 0 < meta["returned"] == meta["total"] - meta["skipped_count"]
        print("[PASS] live", meta["returned"], "listings, skipped", meta["skipped_count"],
              "with unknown fields", len(meta["unknown"]))
