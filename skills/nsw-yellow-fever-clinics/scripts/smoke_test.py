#!/usr/bin/env python3
"""Check the NSW Health directory extract and a live lookup."""
from contextlib import redirect_stdout
import io
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/clinics.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(code, *args, page=PAGE, final=cli.URL):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(0)
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-18" and meta["warning"]
    assert meta["paging_complete"] and not meta["partial"] and meta["total_rows"] == 6
    assert meta["returned"] == 6 and data["results"][0]["phone"] == "(02) 8268 3400"
    assert fixture(0, "--postcode", "2899")["results"][0]["phone"] is None
    repeated = fixture(0, "--suburb", "batemans BAY")["results"]
    assert len(repeated) == 2 and repeated[0] == repeated[1]
    matches = fixture(0, "--suburb", "newcastle", "--name", "FAMILY", "--postcode", "2300")["results"]
    assert matches == data["results"][3:4]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture clinics")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert 0 < meta["returned"] == meta["total_rows"] - meta["skipped_count"]
        print("[PASS] live", meta["latest_data"], meta["returned"], "clinics, skipped", meta["skipped_count"])
