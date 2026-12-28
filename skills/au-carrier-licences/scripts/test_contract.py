#!/usr/bin/env python3
"""Offline repository and ACMA carrier licence contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_listing():
    from unittest import TestCase
    from unittest.mock import patch
    from smoke_test import run
    import cli

    counts = ('<table><thead><tr><th>Status</th><th>Number (14 December 2020)</th></tr></thead><tbody>'
              '<tr><td>Active</td><td>0</td></tr><tr><td>Surrendered</td><td>0</td></tr>'
              '<tr><td>Cancelled</td><td>0</td></tr><tr><td>Total carrier licences granted</td>'
              '<td>0</td></tr></tbody></table></html>')
    with patch.object(cli, "fetch_page", return_value=counts):
        assert run("NBN")[0] == 6
    # The register contains this name and both pages have a "Next up" link.
    body = b'<td class="xl70">Next Generation Voice Pty Ltd</td><a class="next-up sb">Next up:</a></html>'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.URL)):
        assert "Next up" in cli.get(cli.URL)
        with TestCase().assertRaisesRegex(ValueError, "Unexpected register URL"):
            cli.get(cli.COUNTS)
    for pager in ('<a href="?page=2">Next page ›</a>', '<a rel=next href="?page=2">More</a>'):
        with patch.object(cli, "fetch_page", return_value=counts.replace("</html>", pager + "</html>")):
            with TestCase().assertRaisesRegex(ValueError, "Incomplete register"):
                cli.get(cli.COUNTS)
    with patch.object(cli, "fetch_page", return_value=counts.replace("</html>", "<a>Next</a></html>")):
        with TestCase().assertRaisesRegex(ValueError, "Incomplete register"):
            cli.get(cli.COUNTS)


def check_matches_and_skips():
    from unittest.mock import patch
    from smoke_test import run
    import cli

    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(sample.read_text())
    values[0] = values[0].replace("146 294 199", "Registered in New Zealand")
    values[2] = values[2].replace("617 639 380", "ABN 37 428 185 226 (former ABN 66 041 686 215)")
    headings = "".join(f"<th>{c}</th>" for c in cli.COLUMNS)
    page = "".join(f"<table>{headings}<tbody><tr>{v}</tr></tbody></table>" for v in values)
    page += "<div>Last updated: 15 December 2020</div></html>"
    counts = {"Active": 2, "Surrendered": 1, "Cancelled": 1, "Total carrier licences granted": 4}
    date = cli.date(2020, 12, 14)
    with patch.object(cli, "summary", return_value=(date, counts)), patch.object(cli, "get") as fetch:
        for query, n, field in (("“New—Zeāland”", "313", "registration"), ("NBN Corporation", "287", "notes"),
                                ("Licence #287", "287", "number"), ("ACN 054365696", "3", "registration"),
                                ("ABN 66041686215", "467", "registration"),
                                ("ABN 37", "467", "registration"), ("ABN 66 041", "467", "registration")):
            fetch.return_value = page
            code, doc = run(query)
            row, = doc["results"]
            assert code == 0 and row["number"] == n and row["matched_field"] == field
        for query in ("ABN 054365696", "licence 136533741", "ACN 041686215", "66 041", "ABN 66041"):
            assert run(query)[0] == 2
        fetch.return_value = page.replace("054 365 696", "Solomon Islands registration no: 201617748")
        assert run("ACN 201617748")[0] == 2 and run("201617748")[0] == 0
        # A missing trailing cell does not conceal two known surrenders against one.
        short = page.replace(values[0], values[0].rsplit("<td", 1)[0])
        fetch.return_value = short
        assert run("NBN")[1]["meta"]["skipped_count"] == 1
        fetch.return_value = short.replace(">Cancelled<", ">Surrendered<")
        assert run("NBN")[0] == 6
        for damaged in (page.replace("Ausnet Connect Pty Ltd", ""), page.replace(">313<", ">467<"),
                        page.replace(">Cancelled<", ">Unreadable<")):
            fetch.return_value = damaged
            code, doc = run("NBN")
            meta = doc["meta"]
            assert code == 0 and meta["partial"] and meta["total"] == 4 and meta["returned"] == 1
            assert meta["skipped_count"] == (2 if "313" not in damaged else 1)
            assert "Row 1" in meta["skipped"][0]
            code, doc = run("Ausnet")
            assert code == 6 and doc["meta"]["skipped"] == meta["skipped"]


if __name__ == "__main__":
    check_matches_and_skips()
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
