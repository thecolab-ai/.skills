#!/usr/bin/env python3
"""Exercise AFSA directory lookups."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(code, *args, page=PAGE):
    with patch.object(cli.nzfetch, "fetch_json", return_value=page):
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    empty = fixture(0, "--firm", "sample", page=dict(PAGE, recordsTotal=0, recordsFiltered=0, data=[]))
    assert empty["results"] == [] and empty["meta"]["paging_complete"] and "no trustees" in empty["meta"]["note"]
    data = fixture(0, "--firm", "sample")
    m = data["meta"]
    assert m["returned"] == m["total"] == 2 and m["paging_complete"] and not m["partial"]
    first = data["results"][0]
    assert first["practitioner_status"] == "Suspended" and first["first_registered"] == "2012-02-29"
    assert first["profile_url"].endswith("/view/888881?source=registered-trustee")
    assert fixture(0, "--number", "888881")["results"] == [first]
    assert fixture(0, "--state", "vic", "--name", "Trus", "--firm", "GROUP")["results"] == [first]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture trustee filters and suspension")
    code, data = invoke("--state", "NSW")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert 0 < meta["returned"] <= meta["total"] and all(r["state"] == "NSW" for r in data["results"])
        print("[PASS] live NSW", meta["returned"], "of", meta["total"], "skipped", meta["skipped_count"])
