#!/usr/bin/env python3
"""Check the NBS rates without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=None):
    def fetch_page(url, **kwargs):
        if failure:
            raise failure
        return page.encode(), "text/html", final or url

    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch_page):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    invoke("home", final=cli.SOURCE_URL + "/")
    invoke("home", final=cli.SOURCE_URL + "old", expected=6)
    invoke("home", page=PAGE.replace("</html>", '<a href="?page=2">More</a></html>'), expected=6)
    invoke("home", page=PAGE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'), expected=6)
    invoke("home", page="<template>" + PAGE.replace("</html>", "</template></html>"), expected=6)
    data = invoke("home")
    assert data["meta"]["total"] == 3 and data["meta"]["rate_count"] == 13
    assert data["meta"]["paging_complete"] and data["meta"]["freshness_unknown"]
    assert data["results"][0]["rates"][0] == {"label": "6 months fixed", "percent_pa": 3.21}
    extra = PAGE.replace("<td>3.21%", '<td class="special">9.99% p.a.</td><td>3.21%', 1)
    partial = invoke("home", page=extra)
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["rate_count"] == 12
    hidden = PAGE.replace("<td>3.21%", "<td hidden>3.21%", 1)
    assert invoke("home", page=hidden)["meta"]["rate_count"] == 12
    missing = invoke("home", page=PAGE.replace("<td>6 months fixed</td>", "", 1))
    assert missing["meta"]["skipped"][0]["name"] == "6 months fixed"
    two_missing = PAGE.replace("<td>6 months fixed</td>", "", 1).replace("<td>1 year fixed</td>", "", 1)
    assert invoke("home", page=two_missing)["meta"]["rate_count"] == 11
    invoke("home", page=PAGE.replace("1 year fixed", "6 months fixed", 1), expected=6)
    invoke("home", page=PAGE.replace("</html>", '<a href="/page/2/">Next</a></html>'), expected=6)
    invoke("home", page=PAGE.replace("</html>", '<a href="page/2">Next</a></html>'), expected=6)
    assert "3 June 2023" in data["results"][2]["conditions"]
    assert data["results"][0]["variable_effective_from"] == {
        "new_clients": "2023-05-02", "existing_clients": "2023-06-03"}
    invoke("home", page=PAGE.replace("3 June", "31 June"), expected=6)
    assert invoke("terms")["meta"]["rate_count"] == 9
    assert invoke("savings")["meta"]["latest_data"] == "2023-05-10"
    variant = PAGE.replace("NBS Call - All", "NBS “Cāll” – All")
    assert "Cāll" in invoke("savings", page=variant)["results"][0]["rates"][0]["label"]
    base = PAGE.split("</table>", 1)[0].replace(">3.21%", ">from 3.21%") + "</table>"
    lending = "".join(base.replace("NBS Home Loan rates", f"NBS {product} lending rates")
                      for product in ("Business", "Commercial")) + "</html>"
    business = invoke("business", page=lending)
    assert business["meta"]["rate_count"] == 10 and business["meta"]["total"] == 2
    assert all(rate["qualifier"] == "from" for table in business["results"] for rate in table["rates"])
    assert "Commercial" in business["results"][1]["table"]
    invoke("business", page=lending.replace("from 3.21%", "3.21%"), expected=6)
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            lending.replace("from 3.21%", "3.21%", 1).encode(), "text/html", cli.SOURCE_URL)):
        assert cli.main(["business"]) == 0
    assert out.getvalue().count("from 3.21% p.a.") == 9 and "Skipped 1" in out.getvalue()
    for bad in (PAGE.replace("3.21%", "$3.21", 1), PAGE.replace("6 months fixed", "", 1),
                PAGE.replace("<td>3.21% p.a.</td>", "", 1)):
        partial = invoke("home", page=bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"][0]["name"] == "6 months fixed"
        assert partial["meta"]["skipped"][0]["table"] == cli.HOME
        assert partial["meta"]["rate_count"] == 12
        assert partial["results"][0]["rates"][0]["label"] == "1 year fixed"
    call = PAGE.replace("NBS Call - All credit balances", "")
    target = invoke("savings", page=call)
    assert target["meta"]["returned"] == 1 and target["meta"]["total"] == 2
    assert target["results"][0]["table"] == "NBS Target rates"
    invoke("cheque", expected=2)
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">', PAGE.replace("3.21%", "$3.21"),
                 PAGE.replace("<tr>", "", 2), PAGE.replace("existing clients", ""),
                 PAGE.replace("2023", "2099"), PAGE + PAGE):
        invoke("home", page=page, expected=6)
    invoke("terms", page=PAGE.replace("early withdrawal fee", ""), expected=6)
    invoke("home", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("home", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("home", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
