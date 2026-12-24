#!/usr/bin/env python3
"""Exercise synthetic fee tables and check the published schedule."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def fixture():
    groups = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ('<html><meta name="dcterms.modified" content="2025-01-01 11:30:00" />'
            '<h1>Driver and rider licence fees</h1>\nPage generated: 23 December 2026 09:00:00\n')
    for key, (headers, *rows) in groups.items():
        page += f"<h2>{cli.SECTIONS[key]}</h2>"
        if key == "lock":
            page += ("<p>The application fee for an alcohol ignition lock licence is $71.</p>"
                     "<p>Low income example for unscheduled services</p>")
        page += "<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in headers) + "</tr></thead><tbody>"
        for row in rows:
            page += "<tr>" + "".join(f"<td>{value}</td>" for value in row) + "</tr>"
        page += "</tbody></table>"
    return page + "</html>"


def exercise_fixtures():
    page = fixture()

    def run(code, group, data=page, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main(["--json", group]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    meta = run(0, "all")["meta"]
    assert meta["total"] == meta["returned"] == 10 and meta["paging_complete"]
    assert meta["latest_data"] == "2025-01-01" and meta["page_generated"].endswith("+09:30")
    assert run(0, "test")["results"][0]["amount"] == "$12.50"
    assert run(0, "open")["results"][1]["validity"] == "9 years"
    assert run(0, "learner")["results"][0]["item"].endswith("(age restriction)")
    assert run(0, "replacement")["results"][0]["amount"] == "NIL"
    app, lease, service = run(0, "lock")["results"]
    assert app["kind"] == "Fee" and app["amount"] == "$71"
    assert lease["kind"] == "Subsidy fee" and lease["amount"] == "$34 per month"
    assert service["amount"] == "Included in monthly rental"
    run(2, "unknown")
    for bad in ("", page[:-8], page.replace("23 December", "10 December"),
                page.replace("Description", "Other"), page.replace("</tr>", "", 2),
                page.replace("$99", "TBC"), page.replace("$71", ""), page.replace("History search", "Fees"),
                page.replace("</html>", '<a rel="next">More</a></html>')):
        run(6, "all", bad)
    run(4, "open", error=cli.nzfetch.Blocked("403"))
    run(5, "open", error=cli.nzfetch.FetchError("timeout"))
    assert run(4, "open", error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(group="all"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert {r["group"] for r in data["results"]} == set(cli.SECTIONS)
        print("[PASS]", len(data["results"]), "entries", data["meta"]["latest_data"])
