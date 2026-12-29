#!/usr/bin/env python3
"""Exercise Krispy Kreme menu lookups."""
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


PAGE = SAMPLE["page"]


def fixture(code, *args, page=PAGE):
    with patch.object(cli, "fetch_text", return_value=page):
        actual, result = invoke(*args)
        assert actual == code, result
    return result


def fixtures():
    data = fixture(0, "--section", "examples")
    m = data["meta"]
    assert m["total"] == m["returned"] == 3 and m["paging_complete"] and not m["partial"]
    first, second, third = data["results"]
    assert first["qualifier"] == "From" and first["price_aud"] == 9.25 and not first["pack_label"]
    assert second["qualifier"] == "From" and second["pack_label"] == "Dozen"
    assert third["qualifier"] == "Special Price" and third["price_aud"] == 27 and third["pack_label"] == "Pack"
    assert fixture(0, "--name", "EXAMPLE 2")["results"] == [second]


if __name__ == "__main__":
    fixtures()
    print("[PASS] menu prices and qualifiers")
    code, data = invoke("--section", "Combos")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert all(r["section"] == "Combos" and r["price_aud"] > 0 for r in data["results"])
        print("[PASS] live combos", meta["returned"], "of", meta["total"], "skipped", meta["skipped_count"])
