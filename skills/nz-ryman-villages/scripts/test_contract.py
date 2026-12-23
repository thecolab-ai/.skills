#!/usr/bin/env python3
"""Verify directory and map agreement, development labels, filters and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ARGS = ["Auckland", "--option", "dementia"]


def fixture(records=FIX["records"]):
    return ('<html><title>Retirement Villages</title>' + FIX["options"]
            + '<script type="application/json">' + json.dumps(records) + '</script>'
            + "".join(reversed(FIX["cards"])) + "</html>")


def check(reply, code=0, args=ARGS):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.DIRECTORY)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    page = fixture()
    result = check(page)
    assert result["meta"]["scanned"] == result["meta"]["total"] == 2
    assert result["meta"]["directory_updated"] is None
    ordinary, planned = result["results"]
    assert ordinary["development_label"] is None and ordinary["address"].endswith("0626")
    assert planned["development_label"] == "Planned Village" and planned["name"] == "Karaka"
    assert check(page, args=["0626"])["results"] == [ordinary]
    assert check(page, args=["Auckland", "--option", "townhouse"])["results"] == [planned]
    assert check(page, args=["bīrkenhead"])["results"] == [ordinary]
    assert check(fixture([*FIX["records"], {"hidden": True}]))["meta"]["total"] == 2
    for old, new in ((" Planned Village ", ""), ("option_apartment", "other"),
                     ("class=\"card__link\"", "class=\"link\""), ("</html>", ""),
                     ("hospital,dementia", "hospital"), ("0626", "0123")):
        check(page.replace(old, new, 1), 6)
    check(fixture([]), 6)
    check(fixture(FIX["records"][:1]), 6)
    check(fixture(FIX["records"] * 2), 6)
    check("", 6)
    for args in (["626"], ["missing"], [" "], ["Auckland", "--page", "2"],
                 ["Auckland", "--option", "other"], ["0626", "--option", "townhouse"]):
        check(page, 2, args)
    check(cli.nzfetch.Blocked("challenge"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(limited, 4)["retry_after"] == "60"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("visible villages, labels, filters, map agreement and errors")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
