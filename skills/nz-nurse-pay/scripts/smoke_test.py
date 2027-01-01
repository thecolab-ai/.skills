#!/usr/bin/env python3
"""Check the shortened tagged table and the live NZNO PDF."""
import json
from pathlib import Path
from unittest.mock import patch
import zlib

import cli

ROOT = Path(__file__).resolve().parents[1]
CELLS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
INDEX = f'<a href="{cli.PDF.removeprefix(cli.HOST)}">Te Whatu Ora /NZNO Collective Agreement</a></html>'


def pdf(cells):
    page = "[(14)] TJ\n"
    for tag, x, y, value in cells:
        page += f"/P <</MCID {tag}>> BDC\n{x} {y} 63.144 12.72 re\nW* n\n[{value}] TJ\nEMC\n"
    raw = zlib.compress(page.encode())
    header = f"%PDF-1.5\n1270 0 obj\n<<\n/Filter /FlateDecode\n/Length {len(raw)}\n>>\nstream\n"
    return header.encode() + raw + b"\nendstream\nendobj\n%%EOF"


def sample(*args, cells=CELLS, index=INDEX, blob=None, day="2026-12-24"):
    body = pdf(cells) if blob is None else blob
    with patch.object(cli.nzfetch, "fetch_text", return_value=index), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/pdf", cli.PDF)):
        return cli.lookup(args, day)


def fixtures():
    data = sample("registered")
    first, last = data["results"]
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 5
    assert data["meta"]["latest_data"] == "2026-03-01" and data["meta"]["paging_complete"]
    assert first["step"] == 7 and last["label"] == "Step 1 (New Graduate)"
    assert first["annual_nzd"][1] == {"effective_from": "2026-03-02", "amount": 50010}
    assert last["annual_nzd"][2] == {"effective_from": "2027-03-02", "amount": 50041}
    assert sample("registered", "--step", "1")["results"] == [last]
    assert sample("registered", "--step", "4")["error"]["code"] == 6
    top, bottom = sample("enrolled")["results"]
    assert top["annual_nzd"][1]["footnote"].startswith("*Printed rate")
    assert bottom["annual_nzd"][0] == {"effective_from": "2024-04-01", "amount": 50081}


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: linked PDF, dates and positioned amounts")
    result = cli.lookup(["enrolled"])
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
