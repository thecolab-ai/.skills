#!/usr/bin/env python3
"""Audit the skill and exercise Brisbane car park tables without network access."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures, fixture_page  # noqa: E402


def check_answers():
    source = fixture_page().replace(" <h3> Car park features", " EV charging - extra charges may apply <h3> Car park features", 1)
    source = source.replace("How to pay for parking</h3>", "How to pay for parking</h3>"
                            "<h4>Option 1: Cash or card</h4>Cash payment on Level A. Card payment at exit."
                            "<h4>Option 2: Automated payments</h4>Automated payment available."
                            "<a>Sign up to eCom</a>Unrelated navigation", 1)

    def query(park, page=source):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.SOURCE)), \
                redirect_stdout(output):
            code = cli.main([park, "--json"])
        assert code == 0, output.getvalue()
        return json.loads(output.getvalue())

    for broken in (source.replace("<table>", "<table hidden>", 1),
                   source.replace("Card payment", "Changed layout", 1),
                   source.replace("Cash payment", "<del>Cash payment</del>", 1),
                   source.replace("Level B", "<s>Level B</s>", 1),
                   source.replace("extra charges", "<del>extra charges</del>", 1),
                   source.replace("</html>", '<a rel="next" href="?page=2">More rates</a></html>'),
                   f"<template>{source}</template>Maintenance</html>",
                   f"<div hidden>{source}</div>Maintenance</html>",
                   f"<!--{source}-->Maintenance</html>",
                   f"<script>{source}</script>Maintenance</html>"):
        try:
            cli.parse(broken, "king-george")
        except ValueError:
            pass
        else:
            raise AssertionError("unverified park page")
    for broken in (source.replace("Parking is available 24 hours.", "<del>Parking is available 24 hours.</del>"),
                   source.replace("<h4> Reserved monthly parking", "<h4> Reserved monthly parking </h4>"
                                  "$600 per month <h4> Reserved monthly parking")):
        try:
            cli.parse(broken, "wickham")
        except ValueError:
            pass
        else:
            raise AssertionError("unverified Wickham terms")
    for park in ("King George Square", "“Kīng–George”", "king george square car park"):
        m = query(park)["meta"]
        assert m["park"] == cli.PARKS["king-george"] and not m["partial"]
        assert "Level B" in m["features"] and "prams" in m["features"]
        assert "extra charges" in m["charging_notice"] and "extra charges" not in m["hours_and_access"]
        assert "Level A" in m["payment"] and "Automated payment" in m["payment"]
        assert "navigation" not in m["payment"] and m["reserved_monthly"] is None
    assert "footer" not in query("king-george", source.replace("<a>Sign up to eCom</a>", "<nav>footer"))["meta"]["payment"]
    m = query("Wickham Terrace Car Park")["meta"]
    assert m["park"] == cli.PARKS["wickham"] and m["charging_notice"] is None
    assert "full" in m["reserved_monthly"] and "$500 per month" in m["reserved_monthly"]
    assert "phone" not in m["reserved_monthly"]
    for bad in ("TBC", "$,,,", "$50,0"):
        m = query("Wickham Terrace", source.replace("$500", bad))["meta"]
        assert m["reserved_monthly"] is None and "monthly" in m["skipped"][0]
    assert "$1,200 per month" in query("wickham", source.replace("$500", "$1,200"))["meta"]["reserved_monthly"]
    for bad in ("$6?", "$6.0", "$6,00"):
        result = query("wickham", source.replace("$6 flat rate per day", bad + " flat rate per day"))
        assert "Special offer 2" in result["meta"]["skipped"][0]
        assert len(result["results"][-1]["rows"]) == 3

    for value in ("TBC", "<del>$28</del>", '<span hidden>$28</span>',
                  '<span aria-hidden="true">$28</span>', "</td><td>extra"):
        result = query("king-george", source.replace("$28", value, 1))
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "Early bird" in m["skipped"][0]
        assert len(result["results"][0]["rows"]) == 13 and result["results"][0]["rows"][0][1] == "Free"
        assert "Partial" in m["warning"]
    result = query("king-george", source.replace("$11 entry", "?", 1).replace("Special offer 2", "Other", 1))
    assert not result["results"][1]["rows"] and len(result["results"][5]["rows"]) == 3
    assert result["meta"]["skipped_count"] == 2
    with redirect_stdout(io.StringIO()) as out:
        cli.display(result)
    assert "Skipped Motorcycles" in out.getvalue() and "Skipped Special offers" in out.getvalue()
    assert "Level A" in out.getvalue() and "extra charges" in out.getvalue()


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_answers()
        exercise_fixtures()
        result["checks"].append("carpark_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
