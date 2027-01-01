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


def run(code, *flags, fees=FEES, tests=TESTS, final=cli.TESTS):
    replies = [page if isinstance(page, Exception) else (page.encode(), "text/html", url)
               for page, url in ((fees, cli.FEES), (tests, final))]
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=replies) as get:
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
    run(6, "--class", "5", "--fee", "resit", final=cli.ROOT)
    empty = run(0, "--class", "5", "--fee", "resit", final=cli.TESTS + "/")
    assert not empty["results"] and "unknown" in empty["meta"]["note"]
    run(2, "--class", "7")
    run(2, "--fee", "renewal")
    assert "Stale fee" in run(0, fees=FEES.replace("2026-10-19", "2026-01-05"))["meta"]["note"]
    assert "Stale guidance" in run(0, tests=TESTS.replace("2026-02-09", "2020-02-09"))["meta"]["note"]
    run(6, fees="")
    assert [r["cost_nzd"] for r in run(0, "--fee", "‘Re–sīt’", "--stage", "learner")["results"]] == ["54.60"]
    restricted = run(0, "--fee", "new", "--stage", "Restricted")
    assert [r["cost_nzd"] for r in restricted["results"]] == ["167.50", "54.20"]
    assert run(0, "--class", "4", "--stage", "full")["meta"]["returned"] == 2
    assert not run(0, "--class", "4", "--stage", "restricted", "--fee", "new")["results"]
    run(2, "--stage", "provisional")
    for value in ("<del>$96.10</del>", "", "TBC", "$0.00", "$96.1"):
        damaged = FEES.replace("$96.10", value)
        partial = run(0, fees=damaged)
        m = partial["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 13 and m["returned"] == 12
        assert "Learner" in m["skipped"][0] and "Class 1" in m["skipped"][0]
        assert partial["results"][0]["cost_nzd"] == "77.50"
        assert run(6, "--class", "1", "--stage", "learner", "--fee", "new", fees=damaged)["meta"]["skipped"]
    assert run(0, fees=FEES.replace('<td valign="top"><p>$96.10</p> </td>', ""))["meta"]["returned"] == 12
    hidden = FEES.replace('<td valign="top"><p>$96.10', '<td hidden valign="top"><p>$96.10')
    assert run(0, fees=hidden)["meta"]["returned"] == 12
    assert run(0, fees=FEES.replace("Learner licence costs", "Unknown"))["meta"]["skipped_count"] == 4
    for field in ("$96.10", "All class types"):
        assert run(0, fees=FEES.replace(field, "", 1))["meta"]["skipped_count"] == 1
    for before, after in (("16.40", "16.4"), ("16.40", "0.00"), ("Class 1", "Class 7")):
        assert run(0, fees=FEES.replace(before, after, 1))["meta"]["skipped_count"] == 1
    run(6, "--fee", "reschedule", fees=FEES.replace("All class types", ""))
    # A second price under the same stage and class makes both rows ambiguous.
    for number in ("6", "5"):  # individual and grouped class rows
        conflict = FEES.replace(">Class 1<", f">Class {number}<", 1)
        run(6, "--class", number, "--stage", "learner", "--fee", "new", fees=conflict)
        assert run(0, fees=conflict)["meta"]["skipped_count"] == 2
    extra = FEES.replace("</table>", "</table><td>Exceptions apply</td>", 1)
    run(6, fees=extra)
    run(6, fees=FEES.replace("</tr>", "</tr><td>Exceptions apply</td>", 1))
    run(6, tests=TESTS.replace("Class 1", "<s>Class 1</s>"))
    for field in ("</html>", "Licence Class", "Cost", "</td>", "</tr>",
                  'rowspan="4"', 'rowspan="3"', "Current re-sit", "must not", "</table>"):
        run(6, "--fee", "reschedule", fees=FEES.replace(field, "", 1))
    for before, after in (("2026-10-19", "2026-12-29"),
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
