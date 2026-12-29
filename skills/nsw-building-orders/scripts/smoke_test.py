#!/usr/bin/env python3
"""Exercise NSW order lookups."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


PAGE, DATA = SAMPLE["page"], SAMPLE["data"]


def fixture(code, *args, page=PAGE, data=DATA):
    with patch.object(cli, "fetch_register", return_value=page), \
            patch.object(cli, "fetch_orders", return_value=data):
        actual, result = invoke(*args)
        assert actual == code, result
    return result


def fixtures():
    data = fixture(0, "--search", "example")
    m = data["meta"]
    assert m["returned"] == m["total"] == 2 and m["paging_complete"] and not m["partial"]
    first, last = data["results"]
    assert first["title"] == last["title"] == "Example & Company"
    assert first["published"] == "2025-01-03" and first["url"].endswith("/example-1")
    assert fixture(0, "--search", "SITE 1")["results"] == [first]
    assert fixture(0, "--type", "stop-work")["results"] == [last]


if __name__ == "__main__":
    fixtures()
    print("[PASS] register filters and dates")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert meta["returned"] == meta["total"] - meta["skipped_count"]
        assert meta["returned"] or (meta["total"] == 0 and "No orders listed" in meta["note"])
        print("[PASS] live orders", meta["returned"], "of", meta["total"], "skipped", meta["skipped_count"])
