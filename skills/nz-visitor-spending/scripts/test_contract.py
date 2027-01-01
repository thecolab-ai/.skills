#!/usr/bin/env python3
"""Offline checks for rolling periods, partial observations and network failures."""
import json
from copy import deepcopy
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import BODY, ROOT, fixtures
from contract_test import run_contract_test

END = "2026-09-30"


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 5, tzinfo=tz)


def check(code, body=BODY, *args):
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "read_source", side_effect=[body]):
        result = cli.lookup([*args, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    expected = cli.PRODUCT_URL if "--products" in args else cli.URL
    assert result["meta"]["source_url"] == expected and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == []
    return result


def checks():
    fixtures()
    full = check(0)
    assert full["meta"]["total"] == 4 and not full["meta"]["partial"]
    assert check(0, BODY, "--country", "example MARKET")["results"] == full["results"][1:2]
    assert check(0, BODY, "--country", "Exámple–Market")["results"] == full["results"][1:2]
    assert check(0, BODY, "--purpose", "Example purpose")["results"] == full["results"][-1:]
    for args in (("--country", "Other"), ("--purpose", ""), ("--year-ended", "2026-09"),
                 ("--country", "All countries", "--purpose", "All purposes"), ("--page", "2")):
        check(2, BODY, *args)
    old = deepcopy(BODY)
    for series in old[1]["data"].values():
        prior = series["2025-03-31"] = deepcopy(series[END])
        prior["Country"] = [r for r in prior["Country"] if r["Category"] == "All countries"]
    assert check(0, old, "--year-ended", "2025-03-31")["meta"]["total"] == 3
    check(2, old, "--country", "Example market", "--year-ended", "2025-03-31")
    for series in old[1]["data"].values():
        del series[END]
    assert "210 days" in check(0, old)["meta"]["warning"]
    check(6, [])
    blank = deepcopy(BODY)
    for series in blank[1]["data"].values():
        series[END] = {group: [] for group in cli.GROUPS}
    check(6, blank)
    check(6, [dict(BODY[0], nextPage=2), BODY[1]])
    check(6, [dict(BODY[0], publishingDate="2027-01-03 12:00:00"), BODY[1]])
    changed = deepcopy(BODY)
    changed[1]["data"]["Total expenses"] = changed[1]["data"].pop("Total spend")
    check(6, changed)
    broken = deepcopy(BODY)
    cells = broken[1]["data"]["Total spend"][END]["Country"]
    cells[0]["Value"] = 123
    check(6, broken)
    cells[0]["Value"] = 10
    for value in (None, "withheld", False, -1, float("nan")):
        cells[1]["Value"] = value
        result = check(0, broken)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["results"][1]["total_spend_nzd"] is None
        assert result["results"][1]["mean_spend_per_visitor_nzd"] == 21
    cells[1]["Value"] = 0
    assert check(0, broken)["results"][1]["total_spend_nzd"] == 0
    cells.append(dict(cells[1]))
    assert check(0, broken)["results"][1]["total_spend_nzd"] is None
    cells[-1] = None
    assert check(0, broken)["meta"]["skipped"] == ["Country Total spend row 3"]
    check(4, cli.nzfetch.Blocked("403"))
    assert check(4, cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    check(5, cli.nzfetch.FetchError("timeout"))
    check(6, cli.nzfetch.UnexpectedReply("HTML"))


def check_labels():
    cases = (("--country", "USA", ["United States", "U.S.", "United States of America"]),
             ("--country", "UK", ["United–Kingdom", "U.K."]),
             ("--purpose", "Holiday / vacation", ["holiday", "“Vacation”", "Holiday/Vacation"]),
             ("--purpose", "Visiting friends / relatives", ["VFR", "visiting friends and relatives",
                                                           "Visiting friends or relatives"]))
    for switch, category, terms in cases:
        body = json.loads(json.dumps(BODY).replace("Example market" if switch == "--country"
                                                  else "Example purpose", category))
        for term in terms:
            row, = check(0, body, switch, term)["results"]
            assert row["category"] == category and row["total_spend_nzd"] == 11
        check(2, body, "--purpose" if switch == "--country" else "--country", terms[0])


def check_products():
    products = [{"Category": name, "Value": n} for n, name in enumerate(sorted(cli.PRODUCTS))]
    period = {"Country": {"All countries": products, "UK": deepcopy(products)},
              "Travel purpose": {"All purposes": deepcopy(products)}}
    body = [BODY[0], {"data": {END: period}}]
    with patch.object(cli, "read_source", return_value=body) as read:
        cli.lookup(["--products"])
        read.assert_called_once_with(cli.PRODUCT_URL)
    result = check(0, body, "--products", "--country", "United Kingdom", "--year-ended", END)
    assert result["meta"]["units"] == "NZD" and not result["meta"]["partial"]
    assert result["meta"]["total"] == 33 and result["meta"]["returned"] == 11
    assert result["results"][0] == dict(category="UK", breakdown="Country", product="Accommodation", spend_nzd=0)
    ambiguous = deepcopy(body)
    ambiguous[1]["data"][END]["Country"][" UK "] = deepcopy(products)
    check(6, ambiguous, "--products", "--country", "UK")
    duplicate = json.dumps(body).replace('"UK":', '"UK": [], "UK":')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(duplicate.encode(), "application/json", cli.PRODUCT_URL)):
        assert cli.lookup(["--products"])["error"]["code"] == 6
    check(6, [dict(BODY[0], totalPages=2), body[1]], "--products")
    check(5, cli.nzfetch.FetchError("timeout"), "--products")
    check(2, body, "--products", "--purpose", "UK")
    uk = period["Country"]["UK"]
    uk[0] = None
    partial = check(0, body, "--products", "--country", "UK")
    assert partial["meta"]["skipped_count"] == 1 and "Accommodation" in partial["meta"]["skipped"][0]
    uk[0] = deepcopy(products[0])
    uk[0]["Value"] = False
    uk.append(uk[1])
    partial = check(0, body, "--products", "--country", "UK")
    assert partial["meta"]["skipped_count"] == 2 and partial["meta"]["returned"] == 9
    assert "UK: Accommodation" in partial["meta"]["skipped"][0]
    period["Country"]["UK"] = []
    check(6, body, "--products", "--country", "UK")
    assert check(0, body, "--products")["meta"]["skipped"] == ["Country UK"]
    products[0]["Value"] = 1
    check(6, body, "--products")
    check(6, BODY, "--products")
    unknown = {"Country": {"UK": [{"Category": "Other", "Value": 2}]}, "Travel purpose": {}}
    check(6, [BODY[0], {"data": {END: unknown}}], "--products")
    check(6, [BODY[0], {"data": {END: {"Country": {}, "Travel purpose": {}}}}], "--products")
    check(6, [BODY[0], {"data": {END: {"Other": {}}}}], "--products")


def check_redirects():
    body = json.dumps(BODY).encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "application/json", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup([])
        return data.get("error", {}).get("code", 0)

    damaged = body.replace(b"Example market", b"\xff", 1)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (damaged, "application/json", url)):
        result = cli.lookup([])
    assert result["meta"]["partial"] and len(result["results"]) == 4
    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_labels()
    check_products()
    check_redirects()
    checks()
    raise SystemExit(run_contract_test(ROOT))
