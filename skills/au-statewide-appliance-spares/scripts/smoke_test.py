#!/usr/bin/env python3
"""Verify the reduced part listing and one public product."""
import contextlib
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/product.html").read_text()
PART = "filter-water-73975"


def run(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT)
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixture_checks():
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        clock.now.return_value = datetime(2026, 12, 24)
        code, data = run(cli.ROOT + PART)
        assert not code and not data["meta"]["partial"] and data["meta"]["latest_data"] is None
        row, = data["results"]
        assert row["price"] == "46.00" and row["currency"] == "AUD"
        assert row["part_number"] == "5231JA2002A" and row["replaces"] == "ADQ72910911, ADQ72910901"
        assert row["availability"] == "In Stock" and row["price_valid_until"] == "2027-12-31"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture single price, SKU and replaced numbers")
    code, data = run(PART)
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(1)
    else:
        row, = data["results"]
        assert row["part_number"] == "5231JA2002A" and row["currency"] in ("AUD", "NZD")
        print("[PASS] live", row["part_number"], row["currency"], row["price"])
