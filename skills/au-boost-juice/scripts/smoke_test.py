#!/usr/bin/env python3
"""Exercise Boost Juice menu lookups."""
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


def render(data):
    payload = json.dumps({"content": data}, separators=(",", ":"))
    script = '<script>self.__next_f.push([1,' + json.dumps(payload) + '])</script>'
    return ('<html>Choose a store for prices &amp; availability'
            '<button role="tab"><span>SAMPLE</span></button>' + script + '</html>')


def fixture(code, *args, data=SAMPLE, page=None):
    with patch.object(cli, "fetch_text", return_value=render(data) if page is None else page):
        actual, result = invoke(*args)
        assert actual == code, result
    return result


def fixtures():
    data = fixture(0, "--name", "fruit")
    m = data["meta"]
    assert m["verified_variants"] == 3 and m["returned"] == 2 and m["paging_complete"] and not m["partial"]
    first, last = data["results"]
    assert first["price_aud"] == 9.55 and first["energy_kj"] == 1461
    assert last["variant"] == "Med" and last["price_aud"] == 8.05 and last["energy_kj"] == 1049
    assert fixture(0, "--name", "Fruit", "--size", "med")["results"] == [last]
    section = fixture(0, "--section", "sample")
    assert section["meta"]["partial"] and section["results"][-1]["energy_kj"] is None


if __name__ == "__main__":
    fixtures()
    print("[PASS] menu prices and energy by variant")
    code, data = invoke("--name", "Mango")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert all("mango" in r["name"].casefold() for r in data["results"])
        print("[PASS] live mango", meta["returned"], "of", meta["verified_variants"],
              "variants. Skipped", meta["skipped_count"])
