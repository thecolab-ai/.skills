#!/usr/bin/env python3
"""Offline checks for Brisbane closed and awarded tenders."""
from datetime import date
import json
from pathlib import Path

import cli
from smoke_test import PAGE, fixtures, invoke
from contract_test import audit_skill


def check_search():
    assert invoke("closed", "and")["results"][0]["title"] == "Mowbray Park Upgrade"  # Landscape
    assert invoke("awarded", "Program an")["results"][0]["approval_month"] == "2022-10"
    assert invoke("awarded", "CW 31051")["results"] == invoke("awarded", "CW31051")["results"]
    assert invoke("closed", "Doc–115156690")["results"][0]["title"] == "Mowbray Park Upgrade"
    assert invoke("awarded", "Lāmbert and Rehbein")["results"][0]["approval_month"] == "2026-10"
    page = PAGE.replace("Mowbray Park Upgrade", "Owner's Engineer &amp; Services")
    assert invoke("closed", "Owner’s Engineer and Services", page=page)["meta"]["returned"] == 1
    page = PAGE.replace("Order under a Corporate Procurment Arrangement", "Example Ltd<br>Other Ltd")
    data = invoke("awarded", "CW31051", "--include-respondents", page=page)
    row, = data["results"]
    assert row["respondents"] == "Example Ltd | Other Ltd" and "Example" not in row["awarded_to"]
    assert "Bidders excluded" not in data["meta"]["note"]
    assert "respondents" not in invoke("awarded", "CW31051", page=page)["results"][0]
    invoke("awarded", "Example Ltd", "--include-respondents", page=page, code=2)
    invoke("closed", "Mowbray", "--include-respondents", code=2)
    damaged = page.replace("<td>19 weeks</td>", '<td colspan="2">19 weeks</td>')
    m = invoke("awarded", "CW31084", page=damaged)["meta"]
    assert m["skipped_count"] == 1 and "CW31051" in m["skipped"][0]["title"]


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    rows = invoke("awarded", "brenntag australia")["results"]
    assert len(rows) == 1 and "schedule of rates" in rows[0]["estimated_maximum_value"]
    assert invoke("awarded", "asphalt")["meta"]["returned"] == 2
    for args in (["awarded", "sole sourcing"], ["closed", "Brenntag"], ["awarded", " "],
                 ["unknown", "fund"], ["awarded", "asphalt", "--page", "2"]):
        invoke(*args, code=2)
    assert "stale" in invoke("closed", "mowbray", today=date(2027, 5, 1))["meta"]["note"]
    for page in ("", PAGE[:-20], PAGE.replace("<h1>", '<a rel="next"><h1>'),
                 PAGE.replace("</html>", "<nav class='pagination'><a href='?page=2'>2</a></nav></html>"),
                 PAGE.replace("Awarded to", "Bidder"), PAGE.replace("<h4>", "")):
        invoke("awarded", "CW31051", page=page, code=6)
    for page in (PAGE.replace("October 2026", "October 2030", 1),
                 PAGE.replace("Lambert &amp; Rehbein (SEQ) Pty Ltd", ""),
                 PAGE.replace("<td>19 weeks</td>", "")):
        m = invoke("awarded", "CW31084", page=page)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 3
        assert "CW31051" in m["skipped"][0]["title"]
        invoke("awarded", "CW31051", page=page, code=6)
    invoke("closed", "park", page=cli.nzfetch.Blocked("403"), code=4)
    invoke("awarded", "park", page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("closed", "park", page=cli.nzfetch.RateLimited("429", retry_after="9"), code=4)
    assert limited["error"]["retry_after"] == "9"
    print(json.dumps(report))


def check_empty_listing():
    import io
    from contextlib import redirect_stdout
    import re
    from unittest.mock import patch

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty-awards.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL + "/other")):
        assert cli.lookup(["awarded", "park"])["error"]["code"] == 6
    data = invoke("awarded", "park", page=empty)
    assert data["results"] == [] and data["meta"]["placeholders"] == 1
    assert "No tenders listed" in data["meta"]["note"]
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["awarded", "park"]) == 0
    assert "No tenders listed" in out.getvalue() and "latest unknown" in out.getvalue()
    for bad in (empty.replace("N/A", ""), empty.replace("N/A", "Unavailable"),
                empty.replace("</html>", '<a rel=next href="?page=2">More</a></html>'),
                empty.replace("</tbody>", "unavailable</tbody>"),
                re.sub(r"<tr>\s*<td.*?</tr>", "", empty, flags=re.S)):
        invoke("awarded", "park", page=bad, code=6)
    # A populated period cannot vouch for a different, damaged period.
    for replacement in ("", "N/A</td> <td>"):
        damaged = PAGE.replace("<td>N/A</td>", f"<td>{replacement}</td>", 1)
        invoke("awarded", "CW31051", page=damaged, code=6)
    placeholder = re.search(r"<tr> <td>N/A</td>.*?</tr>", PAGE).group()
    invoke("awarded", "CW31051", page=PAGE.replace(placeholder, placeholder * 2), code=6)
    assert "No tenders listed in these tables" not in invoke("awarded", "CW31051")["meta"]["note"]
    headers_only = re.sub(r"<tr>\s*<td.*?</tr>", "", PAGE, flags=re.S)
    invoke("closed", "park", page=headers_only, code=6)


if __name__ == "__main__":
    check_search()
    check_empty_listing()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    main()
