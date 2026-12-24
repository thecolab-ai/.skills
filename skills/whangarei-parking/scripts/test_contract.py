#!/usr/bin/env python3
"""Check units, hours, carpark coverage, targeted notices and outages."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    check(None, 2, "zones", "--zone", "0")
    check(None, 2, "monthly", " ")
    check(page, 2, "monthly", "Elsewhere")
    data = check(page, 0, "zones")
    meta = data["meta"]
    assert meta["listed"] == meta["total"] == 3 and meta["paging_complete"]
    assert meta["latest_data"] is None and "unknown" in meta["warning"]
    assert meta["page_notices"] == ["Sample offer. Only on 1 January 2000."]
    assert meta["zone_rules"].endswith("Example exception.")
    assert [r["per"] for r in data["results"]] == ["hour", "hour", "day"]
    assert data["results"][0]["payable"].endswith("Saturday 8:00am to 1:00pm")
    assert check(page, 0, "zones", "--zone", "3")["results"][0]["time_limit"] == "Unlimited"
    cards = check(page, 0, "monthly", "Rata")
    assert cards["meta"]["listed"] == 4 and cards["meta"]["total"] == 1
    assert cards["results"] == [dict(carpark="Rātā Bay", fee_nzd="11.55", per="month")]
    assert check(page.replace("Carparks", "Other"), 0, "monthly")["meta"]["page_notices"] == []
    for before, after in (("Zone 1", "Zone 2"), ("11.75", "11..75"), ("Fee:", "Tax:"),
                          ("Main Road carpark", "Rātā Bay carpark"), ("Only on 1 January 2000.", ""),
                          ("5:00pm", "5:99pm"), ("hour", "day or hour"), ("public holidays", "")):
        assert before in page
        check(page.replace(before, after, 1), 6, "zones")
    for bad in ("", page[:-10], page + page, page.replace("</html>", '<a rel="next">Next</a></html>')):
        check(bad, 6, "monthly")
    check(cli.nzfetch.Blocked("403"), 4, "monthly")
    check(cli.nzfetch.FetchError("timeout"), 5, "zones")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "zones")["error"]["retry_after"] == "120"
if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["units","hours","coverage","notices","outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
