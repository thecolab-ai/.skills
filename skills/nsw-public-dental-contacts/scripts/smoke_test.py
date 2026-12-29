#!/usr/bin/env python3
"""Check the NSW Health directory extract and a live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")
BODY = (ROOT / "tests/fixtures/contact-centre.csv").read_bytes()


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(code, *args, page=PAGE, body=BODY, final=cli.URL, csv_final=cli.CSV_URL):
    replies = [(page.encode(), "text/html", final), (body, "text/csv", csv_final)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(0, "--postcode", "2000")
    meta = data["meta"]
    assert meta["page_date"] == "2023-08-14" and meta["latest_data"] is None and meta["warning"]
    assert meta["paging_complete"] and not meta["partial"] and meta["total_rows"] == 8
    assert meta["returned"] == 3 and data["results"][1]["phone"] == "02 8336 0621"
    assert data["results"][0]["phone"] == "02 8336 0621 (Adults) & 02 7255 3912 (Child)"
    both = fixture(0, "--suburb", "springFIELD")["results"]
    assert [r["district"] for r in both] == ["Central Coast", "Southern NSW"]
    assert fixture(0, "--suburb", "Springfield", "--postcode", "2630")["results"] == both[1:]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture contacts")
    code, data = invoke("--postcode", "2000")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert all(r["postcode"] == "2000" for r in data["results"])
        assert 0 < meta["returned"] <= meta["total_rows"]
        print("[PASS] live", meta["page_date"], meta["returned"], "of", meta["total_rows"], "skipped", meta["skipped_count"])
