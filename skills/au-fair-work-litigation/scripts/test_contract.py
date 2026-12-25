#!/usr/bin/env python3
"""Check Fair Work annual page structure and outcome context offline."""
from datetime import date
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
P = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = ('<html><h1 class="page-title">2025 to 2026 litigation outcomes</h1>'
        '<article class="node node--type-basic-page node--view-mode-full">'
        '<h2>April 2026 to June 2026</h2>' + P["first"] + '<h2>July 2025 to September 2025</h2>'
        + P["second"] + '</article>Content last updated: 2026-07-27<br><footer><a href="/contact">Contact</a></footer></html>')


def run(page=PAGE, args=None):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        data = cli.run([*(args or ["--year", "2025"]), "--json"], date(2026, 12, 24))
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.fairwork.gov.au"}
        return data


def fixtures():
    data = run()
    first, second = data["results"]
    assert first["listed_date"] == "2026-06-10" and first["penalty_text"] == "$1,100.10"
    assert first["decision_links"][0].endswith("example") and not first["warnings"]
    assert data["meta"]["annual_entries"] == 2 and data["meta"]["paging_finished"]
    assert run(args=["--year", "2025", "--search", "TEST notice"])["results"] == [first]
    print("[PASS] fixture case boundaries and topic search")

    assert second["heading"] == "Example Two & Three" and second["nature_of_proceedings"] is None
    assert second["penalty_text"] == "Test proceeding" and len(second["warnings"]) == 2
    assert not second["decision_links"] and second["decision"] == "Ex tempore"
    broken = run(PAGE.replace('href="https://www.austlii.edu.au/example"', 'href=" broken'))
    row = broken["results"][0]
    assert row["warnings"] and not row["decision_links"] and row["decision"] == "Example decision"
    print("[PASS] fixture blank nature, missing amount and malformed link")

    for bad in (PAGE.replace("10 June 2026", "10 June 2025"), PAGE.replace("Penalty:", "Other:", 1),
                PAGE.replace("</p>", "", 1)):
        partial = run(bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_headings"] == ["Example One Pty Ltd"]
        assert partial["results"] == [second]
        assert run(bad, ["--year", "2025", "--search", "One"])["error"]["code"] == 6
    print("[PASS] fixture unreadable headings isolated")

    for value in ("", "absent"):
        assert run(args=["--year", "2025", "--search", value])["error"]["code"] == 2
    old = PAGE.replace("2026-07-27", "2025-08-01")
    assert "150 days" in cli.parse(old, 2025, date(2026, 2, 1))[1]["warning"]
    assert run(args=["--year", "2027"])["error"]["code"] == 2
    for bad in ("", PAGE[:-8], PAGE.replace("<h3>", "<h4>"), PAGE.replace("2026-07-27", "2027-01-01"),
                PAGE.replace("2026-07-27", "2023-01-01"), PAGE.replace("<html>", '<html><a rel="next">'),
                PAGE.replace("</html>", '<a class="next" href="/more">2</a></html>')):
        assert run(bad)["error"]["code"] == 6
    print("[PASS] fixture invalid input, changed, paged and stale responses")

    assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture blocked, offline and limited")


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
