#!/usr/bin/env python3
"""Check the shortened tagged table and the live Ministry PDF."""
import json
from pathlib import Path
from unittest.mock import patch
import zlib

import cli

ROOT = Path(__file__).resolve().parents[1]
CELLS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
INDEX = f'<a href="{cli.PDF}?VersionId=example">Agreement</a></html>'


def pdf(cells):
    page = "(18 3.2 Base Salary Scale  Step )Tj\n"
    for tag, x, y, value in cells:
        page += f"/P <</MCID {tag} >>BDC\n{x} {y} 94.441 14.28 re\nW n\n[{value}]TJ\nEMC\n"
    raw = zlib.compress(page.encode())
    header = f"%PDF-1.6\n38 0 obj\n<</Filter/FlateDecode/Length {len(raw)}>>stream\n"
    return header.encode() + raw + b"\nendstream\nendobj\n%%EOF"


def sample(*args, cells=CELLS, index=INDEX, blob=None, day="2026-12-24"):
    body = pdf(cells) if blob is None else blob
    with patch.object(cli.nzfetch, "fetch_text", return_value=index), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/pdf", cli.PDF)):
        return cli.lookup(args, day)


def fixtures():
    data = sample()
    first, last = data["results"]
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 8
    assert data["meta"]["latest_data"] == "2026-08-24" and data["meta"]["paging_complete"]
    assert first["step"] == 1 and last["step"] == 10
    assert first["annual_nzd"][1] == {"effective_from": "2026-04-02", "amount": 50009}
    assert last["annual_nzd"][2] == {"effective_from": "2027-01-28", "amount": 50002}
    assert sample("--step", "10")["results"] == [last]
    assert sample("--step", "4")["error"]["code"] == 6


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: linked PDF, dates and positioned amounts")
    result = cli.lookup([])
    if "error" in result:
        if result["error"]["code"] in (4, 5):
            print("[SKIP]", result["error"]["message"])
        else:
            print("[FAIL]", result["error"]["message"])
            raise SystemExit(1)
    else:
        meta = result["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        assert all(len(r["annual_nzd"]) == 3 for r in result["results"])
        print("[PASS] live steps", meta["returned"], "skipped", meta["skipped"])
