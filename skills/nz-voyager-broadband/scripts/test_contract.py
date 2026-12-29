#!/usr/bin/env python3
"""Check Voyager plans without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HOME, HYPER = [(ROOT / "tests/fixtures" / f"{p}.html").read_text(encoding="utf-8")
               for p in ("home", "hyper")]


def invoke(*args, expected=0, home=HOME, hyper=HYPER):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[home, hyper]):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] is None and meta["freshness_unknown"] and meta["paging_complete"]
    assert meta["total"] == meta["returned"] == 5
    starter, fibre = invoke("--service", "fibre")["results"]
    assert starter["monthly_nzd"] == 100 and not starter["starting_price"]
    assert starter["price_notice"] == {"effective_nz": "2090-02-01", "from_monthly_nzd": 120}
    assert fibre["starting_price"] and "500/100" in fibre["speed"] and "920/500" in fibre["speed"]
    rows = invoke("--service", "hyperfibre")["results"]
    assert [r["monthly_nzd"] for r in rows] == [102, 103]
    assert all(r["contract"] == "12 Month Contract" and r["source_url"] == cli.HYPER for r in rows)
    assert invoke("--service", "dsl")["results"][0]["contract"] == "No Contract"
    invoke("--service", "business", expected=2)
    old = invoke(home=HOME.replace("2090", "2020"))
    assert "price change date reached" in old["meta"]["conditions"] and len(old["results"]) == 5
    for page in ("", HOME[:-10], HOME + '<a rel="next">',
                 HOME + "<a class='next' href='?page=2'>2</a>", HOME + '<a href="?page=2">Next page</a>', HOME.replace("From $", "$"),
                 HOME.replace("102", "110"),
                 HOME.replace("Up to 920/500 Mbps", ""), HOME.replace("Unlimited Data", "100GB"),
                 HOME.replace("Pricing starting from", "Conditions apply")):
        invoke(home=page, expected=6)
    for page in ("", HYPER.replace("4000Mbps Upload", ""), HYPER.replace("102/mo", "101/mo")):
        invoke(hyper=page, expected=6)
    invoke(home=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(hyper=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(hyper=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
