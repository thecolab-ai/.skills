#!/usr/bin/env python3
"""Offline Barbeques Galore Australia checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        for key in ("</html>", "DIMENSIONS", "data-sku", "ZGTGC", "Product ID", "Fuel", "$499.00",
                    "$599.00", "selected", "</dd>", "813 mm", "data-sticky-price"):
            fetch.return_value = PAGE.replace(key, "", 1)
            assert run(ITEM)[0] == 6, key
        fetch.return_value = PAGE.replace(
            '<dt>Size (mm)</dt><dd>W 1174 × D 579 × H 462 <a>See dimensions</a></dd>',
            '<dt>Burners</dt><dd>2 (Twin Grill)</dd>')
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["label"] == "Burners"
        assert [row["value"] for row in doc["results"] if row["group"] == "DIMENSIONS"] == ["462 mm", "813 mm"]
        fetch.return_value = fetch.return_value.replace("DIMENSIONS", "OTHER")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("<dt>Fuel</dt><dd>LPG</dd>", "")
        assert run(ITEM)[0] == 0
        for heading in ("Dimensions", "DIMENSIONS & COOKING AREA", "Dimensions & Cooking Area"):
            fetch.return_value = PAGE.replace("DIMENSIONS", heading.replace("&", "&amp;"))
            code, doc = run(ITEM)
            assert not code and doc["results"][0]["label"] == "Size (mm)"
            assert [r["value"] for r in doc["results"] if r["group"] == heading] == ["462 mm", "813 mm"]
        fetch.return_value = PAGE.replace("<h3>MODEL</h3>", "<h3>Dimensions</h3>")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("$599.00", "").replace("data-variant-compare>", "data-variant-compare hidden>")
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["compare_at_aud"] is None
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["SKU, prices and dimensions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
