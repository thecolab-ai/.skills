#!/usr/bin/env python3
"""Check Barbeques Galore Australia and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/page.html").read_text()


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.ROOT)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


ITEM = "ziggy-classic-twin-grill-lpg-bbq-gunmetal-grey"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None

        assert doc["meta"]["price_aud"] == "499.00" and doc["meta"]["compare_at_aud"] == "599.00"
        assert len(doc["results"]) == doc["meta"]["total_selected_specs"] == 5
        assert doc["results"][2]["value"] == "462 mm" and doc["results"][3]["value"] == "813 mm"
        assert doc["results"][4]["label"] == "Cart"


def main():
    fixture_checks()
    print("[PASS] fixture: SKU, prices and dimensions")
    code, doc = run("beefmaster-classic-t-series-4-burner-built-in-bbq")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    print("[PASS] live", len(doc["results"]), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
