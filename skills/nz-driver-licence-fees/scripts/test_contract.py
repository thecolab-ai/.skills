#!/usr/bin/env python3
"""Check fee layout, guidance, filters, stale responses and errors."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import FEES, TESTS, fixtures


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        assert tz is cli.NZ
        return cls(2026, 12, 23, tzinfo=tz)


def run(code, *flags, fees=FEES, tests=TESTS):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", side_effect=[fees, tests]) as get:
        result = cli.read([*flags, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        get.assert_not_called()
    if code:
        assert not result["results"]
    else:
        assert [x.args[0] for x in get.call_args_list] == [cli.FEES, cli.TESTS]
    return result


def check():
    fixtures()
    data = run(0, "--class", "1")
    meta = data["meta"]
    assert meta["returned"] == 7 and meta["total"] == 13 and meta["paging_complete"]
    assert meta["latest_data"] == "2026-10-19" and meta["test_conditions"]["latest_data"] == "2026-02-09"
    assert meta["source_url"] == cli.FEES and meta["test_conditions"]["source_url"] == cli.TESTS
    assert [r["cost_nzd"] for r in data["results"]] == ["96.10", "167.50", "98.90", "54.60", "102.80", "71.90", "16.40"]
    assert [r["cost_nzd"] for r in run(0, "--class", "4", "--fee", "new")["results"]] == ["27.10", "39.80"]
    assert len(run(0, "--class", "6")["results"]) == 4
    empty = run(0, "--class", "5", "--fee", "resit")
    assert not empty["results"] and "unknown" in empty["meta"]["note"]
    run(2, "--class", "7")
    run(2, "--fee", "renewal")
    assert "Stale fee" in run(0, fees=FEES.replace("2026-10-19", "2026-01-05"))["meta"]["note"]
    assert "Stale guidance" in run(0, tests=TESTS.replace("2026-02-09", "2020-02-09"))["meta"]["note"]
    run(6, fees="")
    for field in ("</html>", "Licence Class", "Cost", "</td>", "</tr>", "$96.10", "All class types",
                  'rowspan="4"', 'rowspan="3"', "Current re-sit", "must not", "</table>"):
        run(6, "--fee", "reschedule", fees=FEES.replace(field, "", 1))
    for before, after in (("2026-10-19", "2026-12-29"),
                          ("16.40", "16.4"), ("16.40", "0.00"), ("Class 1", "Class 5"),
                          ("</table>", "</table><p>Exceptions apply</p>"), ("</body>", "<table></table></body>")):
        run(6, fees=FEES.replace(before, after, 1))
    for field in ("2026-02-09", "Class 1", "re-sit fee", "initial test", "</li>"):
        run(6, tests=TESTS.replace(field, ""))
    run(4, fees=cli.nzfetch.Blocked("403"))
    assert run(5, tests=cli.nzfetch.FetchError("timeout"))["meta"]["source_url"] == cli.TESTS
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, tests=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture licence fees, grouped classes, dates and failed fetches")
