#!/usr/bin/env python3
"""Exercise CDR paging and product details with a trimmed bank record."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def page(rows, total=1, pages=1, more=False):
    number = 1 if more else pages
    url = cli.BANKS["anz"][1] + f"/banking/products?effective=CURRENT&page-size=100&page={number}"
    links = {"self": url}
    if more:
        links["next"] = url.removesuffix("page=1") + "page=2"
    return {"data": {"products": rows}, "meta": {"totalRecords": total, "totalPages": pages},
            "links": links}


def fixtures():
    row = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    summary = {k: v for k, v in row.items() if k not in ("depositRates", "fees")}
    args = ("anz", "--id", row["productId"])
    with patch.object(cli, "fetch_json") as fetch:
        for bad in (("bad",), ("anz", "--id", "../"), ("nab", "--search", " ")):
            assert run(*bad)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = page([summary])
        assert run("anz", "--id", "missing")[0] == 2
        assert run("anz", "--search", "missing")[0] == 2
        first = page([dict(summary, productId="x", name="Other")], 2, 2, True)
        fetch.side_effect = [first, page([summary], 2, 2)]
        code, data = run("anz", "--search", "progress")
        assert code == 0 and data["results"] == [summary] and data["meta"]["pages_read"] == 2
        assert fetch.call_args.args[0].startswith("https://api.anz/") and "page=2" in fetch.call_args.args[0]
        fetch.side_effect = [page([summary]), {"data": row}]
        code, data = run(*args)
        assert not code and data["results"] == [row] and data["meta"]["latest_data"] == row["lastUpdated"]
        var_fee = dict(row, fees=[{"name": "Early withdrawal", "feeType": "EXIT", "feeMethodUType": "variable"}])
        fetch.side_effect = [page([summary]), {"data": var_fee}]
        code, data = run(*args)
        assert code == 0 and data["results"] == [var_fee]
        var_null = dict(row, fees=[{"name": "Early withdrawal", "feeType": "EXIT", "feeMethodUType": "variable", "variable": None}])
        fetch.side_effect = [page([summary]), {"data": var_null}]
        assert run(*args)[0] == 0
        fetch.side_effect = None
        for bad in (page([]), page([summary], 2), page([summary], 2, 2), page([summary, summary], 2),
                    page([dict(summary, lastUpdated="")]), page([dict(summary, effectiveTo="2001-01-01T00:00:00Z")]),
                    {"data": {"items": []}}):
            fetch.return_value = bad
            assert run("anz")[0] == 6
        fetch.return_value = page([dict(summary, lastUpdated="2099-01-01T00:00:00Z")])
        assert run("anz")[1]["meta"]["date_warning"]
        for bad in (summary, dict(row, productId="x"), dict(summary, fees=[{}]),
                    dict(summary, fees=[{"name": "Fee", "feeType": "EXIT", "feeMethodUType": "variable", "variable": "bad"}]),
                    dict(summary, fees=[{"name": "Fee", "feeType": "EXIT", "feeMethodUType": "fixedAmount"}]),
                    dict(summary, depositRates=[{"depositRateType": "BONUS", "rate": "5%"}])):
            fetch.side_effect = [page([summary]), {"data": bad}]
            assert run(*args)[0] == 6
        for broken in (page([], 0, 0), dict(page([summary], 2, 2), links={"self": cli.BANKS["anz"][1]})):
            fetch.side_effect = [first, broken]
            assert run("anz")[0] == 6
        fetch.side_effect = [first, cli.nzfetch.RateLimited("HTTP 429", retry_after="60")]
        code, data = run("anz")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("nab")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("commbank")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture catalogue, details, failures and dates")
    code, data = run("anz", "--search", "Saver")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all("saver" in r["name"].casefold() for r in data["results"])
    print("[PASS] live ANZ saver listings", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
