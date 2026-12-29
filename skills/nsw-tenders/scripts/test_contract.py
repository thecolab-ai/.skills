#!/usr/bin/env python3
"""Offline tests for buy NSW search cards and result ranges."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:00:00+00:00")


def run(page, *args, now=NOW):
    with patch.object(cli, "fetch_text", side_effect=[page]) as fetch:
        data = cli.run(["--query", "water", *args, "--json"], now)
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"buy.nsw.gov.au"}
        assert data["meta"]["retrieved_at"].endswith("Z")
        return data


def fixtures():
    start, end = SAMPLE["opening"], SAMPLE["closing"]
    card = SAMPLE["opportunity"]
    page = start + card + end
    data = run(page)
    row, = data["results"]
    assert row["reference"] == "EXAMPLE-1" and row["agency"] == "Sample Office"
    assert row["title"] == "Example & works" and row["categories"] == ["Category A", "Category B"]
    assert row["opportunity_type"] == "Request for tender (RFT)" and row["closes"] == "19-Jan-2027 15:00"
    assert data["meta"]["latest_data"] is None and data["meta"]["paging_finished"]
    assert run(page, now=datetime.fromisoformat("2027-01-19T04:00:00+00:00"))["error"]["code"] == 6
    proposed = page.replace("See details", "Details").replace("Request for tender", "Proposed opportunity")
    assert run(proposed)["results"][0]["opportunity_type"] == "Proposed opportunity (RFT)"
    detail = '<p class="limit L5">Cleaning &amp; repairs</p>'
    described = card.replace("<div>", detail + "<div>")
    pair = start.replace("1-1 of 1", "1-2 of 2") + described + SAMPLE["scheme"] + end
    for old, new in (("2099", "2020"), ("Agency</dt><dd>Sample Office", "Agency</dt><dd>"),
                     ("EXAMPLE-2</li>", "EXAMPLE-2</li><li>extra reference</li>"),
                     ("Example scheme", "\ufffd"), ("<h3>Example scheme</h3>", "")):
        broken = pair.replace(SAMPLE["scheme"], SAMPLE["scheme"].replace(old, new))
        partial = run(broken)
        assert partial["results"] == [dict(row, description="Cleaning & repairs")]
        assert partial["meta"]["skipped"] == ["EXAMPLE-2"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["total"] == 2 and partial["meta"]["returned"] == 1
        assert partial["meta"]["paging_finished"] and "EXAMPLE-2" in partial["meta"]["warning"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_text", return_value=broken), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        assert cli.main(["--query", "water"]) == 0
    assert "Cleaning & repairs" in out.getvalue() and "Skipped 1" in out.getvalue()
    print("[PASS] fixture raw fields, unknown update and Sydney daylight time")

    first = start.replace("1-1 of 1", "1-10 of 11") + "".join(
        card.replace("0000\">See", f"{i:04d}\">See") for i in range(10)) + end
    assert run(first)["meta"]["next_page"] == 2
    partial = run(first.replace("Closes:", "Closed:", 1))
    assert partial["meta"]["next_page"] == 2 and partial["meta"]["returned"] == 9
    assert partial["meta"]["skipped"] == ["EXAMPLE-1"] and partial["meta"]["total"] == 11
    second = start.replace("1-1 of 1", "11-11 of 11") + SAMPLE["scheme"] + end
    data = run(second, "--page", "2")
    assert data["meta"]["total"] == 11 and data["meta"]["next_page"] is None
    assert data["results"][0]["opportunity_type"] == "Schemes"
    assert run(second)["error"]["code"] == 6
    assert run(first, "--page", "2")["error"]["code"] == 6
    assert run(second, "--page", "3")["error"]["code"] == 2
    print("[PASS] fixture schemes, first and last pages and ignored paging")

    # The live empty page has a styled heading and navigation above and below the list.
    live = (ROOT / "tests/fixtures/empty.html").read_text()
    empty = live.replace("zzzxqnomatch789", "water")
    assert run(empty)["meta"]["total"] == 0
    heading = (ROOT / "tests/fixtures/empty-heading.txt").read_text().strip()
    assert run(start.replace("Displaying 1-1 of 1 results", heading) + end)["error"]["code"] == 6
    assert run(live.replace("zzzxqnomatch789", "rel=next"), "--query", "rel=next")["meta"]["total"] == 0
    macron = live.replace("zzzxqnomatch789", "Wazzzxqnomatch")
    assert run(macron, "--query", "Wāzzzxqnomatch")["meta"]["total"] == 0
    normal = page.replace('value="water"', 'value="RFT-2019406"')
    assert run(normal, "--query", "“RFT–2019406”")["meta"]["source_url"].endswith("query=RFT-2019406")
    assert run(page, "--query", "‘wāter’")["results"] == [row]
    assert run(page, "--query", "RFT–2019406")["error"]["code"] == 6
    for bad in (empty.replace("<html>", "<html><h1>Service unavailable</h1>"),
                empty.replace("Top pagination", "Unknown"),
                empty.replace("</nav>", '<a href="?page=2">2</a></nav>', 1),
                empty.replace("</html>", '<link rel=next href="?page=2"></html>'),
                empty.replace("</nav>", '<a href="?page=2">2</a></nav>'),
                empty.replace("</ul>", card + "</ul>"),
                empty.replace("</nav>", "", 1), empty.rsplit("</nav>", 1)[0] + "</html>",
                empty.replace("</h2>", "</h2><p>Unable to load</p>")):
        assert run(bad)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = empty.encode(), "text/html", cli.SEARCH.rstrip("/") + "?query=water"
        assert cli.run(["--query", "water"], NOW)["meta"]["total"] == 0
        get.return_value = empty.encode(), "text/html", cli.SEARCH
        assert cli.run(["--query", "water"], NOW)["error"]["code"] == 6
        get.return_value = second.encode(), "text/html", cli.SEARCH + "?query=water"
        assert cli.run(["--query", "water", "--page", "2"], NOW)["error"]["code"] == 6
    result = run(empty)
    assert result["results"] == [] and "No opportunities listed" in result["meta"]["warning"]
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_text", side_effect=[empty]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--query", "water", *flags]) == 0
        assert "No opportunities listed" in out.getvalue()
    broken = empty.replace("</html>", "<a rel='next'>Next</a></html>")
    with patch.object(cli, "fetch_text", side_effect=[broken]), redirect_stdout(io.StringIO()):
        assert cli.main(["--query", "water", "--json"]) == 6
    assert run(empty.replace("No opportunity", "Unavailable<!--No opportunity").replace("</h2>", "--></h2>"))["error"]["code"] == 6
    assert run(empty.replace("</h2>", "</h2><script>offline</script>"))["error"]["code"] == 6
    assert run("<!--" + empty + "-->")["error"]["code"] == 6
    assert run(start.replace("1-1 of 1", "0-0 of 0") + end)["error"]["code"] == 6
    assert run(empty, "--page", "2")["error"]["code"] == 6
    assert run(start + end)["error"]["code"] == 6
    for args in (("--page", "0"), ("--agency", "missing"), ("--query", " ")):
        assert run(page, *args)["error"]["code"] == 2
    for old, new in (("water", "other"), ("Agency", "Agent"), ("1-1 of 1", "1-2 of 2"),
                     ("</html>", ""), ("2027", "2024"), ("Closes:", "Closed:"), (card, ""),
                     ("EXAMPLE-1", ""), ("15:00", "25:00"), ("prcOpportunity", "private")):
        assert old in page
        assert run(page.replace(old, new))["error"]["code"] == 6
    print("[PASS] fixture empty and stale results, mismatched search and changed markup")

    for problem, code in (("", 4), (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                          (cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)):
        issue = run(problem)
        assert not issue["results"] and issue["error"]["code"] == code
    assert issue["error"]["retry_after"] == "30"
    print("[PASS] fixture empty response, blocked, timeout and 429")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        sys.exit(1)
    fixtures()
