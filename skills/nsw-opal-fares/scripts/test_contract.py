#!/usr/bin/env python3
"""Check fare rows, separate text references and failure behaviour offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import page, check_fixture
from contract_test import audit_skill

ADULT = page()
GOLD = page(True)


def check(args=("adult",), code=0, source=ADULT):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]) as fetch, redirect_stdout(io.StringIO()) as out:
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == actual, data
    meta = data["meta"]
    assert meta["source_url"] and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
        assert fetch.call_count == int(code != 2)
    else:
        assert meta["latest_data"] is None and meta["total"] == 9
        assert meta["paging_complete"] and meta["returned"] == len(data["results"])
    return data


def main():
    check_fixture()
    assert check()["results"][0]["fares_aud"]["Adult off-peak fare"] == "$0.95"
    ferry = check(("adult", "--mode", "ferry"))
    assert ferry["meta"]["returned"] == 3
    assert ferry["results"][2]["fares_aud"]["Adult fare"] == "$1.11 ($0.95 off-peak)"
    assert check(("gold",), source=GOLD)["results"][6]["fares_aud"]["Gold Opal off-peak fare"] == "$0.95"
    for args in ((), ("senior",), ("adult", "--mode", "unknown")):
        check(args, 2)
    for old, new in (("4+ km", "6+ km"), ("$0.95", ""), ("$15.20", "$15.222"), ("Adult peak", "Child peak"),
                     ("Ferry fares", "Rail fares"), ("Newcastle Stockton ferry", "Other"), ("$3.33", "$3"),
                     ("Sydney Airport", ""), ("</tr>", ""), ("<td>", '<td colspan=2>'),
                     ("</html>", ""), ("<html>", '<html><a rel="next">')):
        assert old in ADULT
        check(code=6, source=ADULT.replace(old, new, 1))
    for bad in (GOLD.replace("$2d", "$3d"), GOLD.replace("2d:T", "2d:T0f00"), GOLD[:-40]):
        check(("gold",), 6, bad)
    check(("gold",), 6)
    for bad in ("", ADULT + ADULT, "<html>Denied</html>"):
        check(code=6, source=bad)
    check(code=5, source=cli.nzfetch.FetchError("timeout"))
    check(code=4, source=cli.nzfetch.Blocked("403"))
    assert check(code=4, source=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
