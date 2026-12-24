#!/usr/bin/env python3
"""Exercise incomplete pages, inconsistent gauges and crossed rule columns."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixtures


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
    dam, rules = fixtures()
    check(None, 2, "restrictions", " ")
    check(None, 2, "restrictions", "--sector", "other")
    check(rules, 2, "restrictions", "Absent")
    data = check(dam, 0, "dams")
    assert data["meta"]["latest_data"] == "2020-07-01" and data["meta"]["warnings"]
    assert [r["percent_full"] for r in data["results"]] == [54, 61]
    data = check(rules, 0, "restrictions", "--sector", "residential", "ACTIVITY 0")
    meta = data["meta"]
    assert meta["listed"] == 28 and meta["total"] == 4 and meta["paging_complete"]
    assert meta["notice"] == "Example notice." and meta["latest_data"] is None and meta["warnings"]
    assert meta["definitions"]["Level 2"] == "Second."
    assert all(r["sector"] == "residential" and r["levels"]["Level 3"] == "No" for r in data["results"])
    assert check(rules, 0, "restrictions", "use 0", "--sector", "commercial")["meta"]["total"] == 8
    for bad in ("", dam[:-10], dam + dam, dam.replace("54%", "45%"), dam.replace("61", "110"),
                dam.replace("Whau Valley", "Wilsons"), dam.replace("July 2020", "July 2999")):
        check(bad, 6, "dams")
    for bad in ("", rules[:-12], rules.replace("Example notice.", ""), rules.replace("No", "N/A", 1),
                rules.replace("Level 2</th>", "Level 3</th>", 1), rules.replace("Commercial", "Other"),
                rules.replace("Use 1", "Use 0", 1), rules.replace("<td>Yes</td>", "", 1),
                rules.replace("</html>", '<a rel="next">Next</a></html>')):
        check(bad, 6, "restrictions")
    check(cli.nzfetch.Blocked("403"), 4, "dams")
    check(cli.nzfetch.FetchError("timeout"), 5, "restrictions")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "dams")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["storage", "restrictions", "coverage", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
