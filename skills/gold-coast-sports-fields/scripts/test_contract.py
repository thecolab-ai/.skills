#!/usr/bin/env python3
"""Offline council table integrity, update and transport tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ROW, OTHER, fixture, page
from contract_test import audit_skill


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 24, tzinfo=tz)


def check(*args, html=page(), expected=0, failure=None):
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "fetch_page", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def check_redirects():
    from unittest import TestCase
    url = cli.URL
    equivalent = cli.URL + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in ("https://" + cli.HOST + "/",):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    check(html=page(""), expected=6)
    check(html=page("").replace("</table>", "</table>Unavailable"), expected=6)
    variant = page().replace("Sample Park", "D'Arcy Park")
    assert check("--park", "D’Arcy", html=variant)["results"][0]["park"] == "D'Arcy Park"
    hit = check("--park", "SCHOOL")
    assert hit["meta"]["warnings"] and hit["meta"]["returned"] == 1
    assert hit["results"][0]["park"] == "Example School"
    assert check(html=page().replace("8:30am", "2pm"))["meta"]["latest_data"].endswith("14:00:00+10:00")
    dotted = check(html=page().replace("8:30am", "8.30am"))["meta"]
    assert dotted["latest_data"] == "2026-12-23T08:30:00+10:00"
    conflict = check(html=page().replace("Wednesday", "Monday"))["meta"]
    assert conflict["latest_data"] is None and "Monday" in conflict["printed_update"]
    assert "weekday" in conflict["warnings"][0]
    skew = page().replace("Wednesday 23", "Thursday 24").replace("8:30am", "12:04am")
    assert check(html=skew)["meta"]["returned"] == 2
    for term in ["", " ", "unknown"]:
        check("--park", term, expected=2)
    for broken in [ROW.replace("Junior", "\ufffd"), ROW.replace("<td>", "<td hidden>", 1),
                   ROW.replace("<tr>", '<tr style="display:none">'), ROW.replace("Junior", "<del>Junior</del>"),
                   ROW.replace("<td>", '<td colspan="2">', 1), ROW.replace("Sample Park", "")]:
        meta = check(html=page(broken + OTHER))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        check("--park", "Sample", html=page(broken + OTHER), expected=6)
    repeated = check(html=page(ROW + OTHER + ROW.replace("pitch 2", "pitch 1")))
    assert repeated["meta"]["skipped_count"] == 2 and repeated["results"] == hit["results"]
    for bad in ["", page("<tr>"), page()[:-10], page().replace("Status", "Type"),
                page().replace("23 December", "33 December"), page().replace("8:30am", "25:00pm"),
                page().replace("Wednesday 23", "Friday 25"), page().replace("<tbody>", "<tbody hidden>"),
                page().replace("</html>", '<a rel="next">Next</a></html>')]:
        check(html=bad, expected=6)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
