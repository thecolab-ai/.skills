#!/usr/bin/env python3
"""Exercise Sal's visible size key, both price groups and gallery-only pizzas."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    sample = (ROOT / "tests/fixtures/menu.html").read_text(encoding="utf-8")
    counts = {"Classic Pizzas": 1, "Legendary Pizzas": 1}

    def run(args, code=0, reply=sample):
        output = io.StringIO()
        with patch.object(cli, "PICTURED", 3), patch.object(cli, "PRICE_COUNTS", counts), \
                redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["priced"] == 2 and data["meta"]["pictured"] == 3
        assert data["meta"]["latest_data"] == "2026-10-06T23:39:59+00:00"
        return data["results"]

    assert len(run([])) == 3
    cheese, = run(["cheese"])
    assert cheese["pizza_14_inch_nzd"] == 29 and cheese["slice_nzd"] == 7
    double, cupped = run(["PÉPPERONI"])
    assert double["pizza_18_inch_nzd"] == 52 and double["category"] == "Legendary Pizzas"
    assert not cupped["price_listed"] and cupped["slice_nzd"] is None
    run(["unknown"], 2)
    run([" "], 2)
    for old, new in (("2026-", "2099-"), ("14\"", "16\""), ("icon--half", "icon--whole"),
                     ("Cupped Pepperoni", "Cheese"), ("Double Pepperoni</h4>", "Cheese</h4>"),
                     (">29<", "><"), (">42<", ">POA<"), ("</li>", ""), ("</html>", ""),
                     ("</html>", "<a rel='next' href='/menu/page/2/'>More</a></html>"),
                     ("</html>", '<!--><a href="/menu/page/2/">Next</a><!-- --></html>'),
                     ("</html>", '<a href="/menu/page/2/">Next</a></html>')):
        run([], 6, sample.replace(old, new, 1))
    run([], 6, "<html></html>")
    run([], 4, cli.nzfetch.Blocked("challenge"))
    run([], 5, cli.nzfetch.FetchError("timeout"))
    assert run([], 4, cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("pizza_prices")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
