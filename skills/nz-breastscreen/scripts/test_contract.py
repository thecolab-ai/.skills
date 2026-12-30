#!/usr/bin/env python3
"""Offline checks for mobile mammography dates and table scope and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None, redirect=""):
    response = (body.encode(), "text/html", cli.URL + redirect)
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", return_value=response, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    invoke(6, body=BODY.replace("<strong>2025", "<strong>202?", 1))
    invoke(6, body=BODY.replace("<strong>2025</strong>", "202?", 1))
    invoke(6, body=BODY.replace("</html>", '<a href="?page=2">Next</a></html>'))
    valley = BODY.replace("Site TBC", "The Hidden Valley", 1)
    assert invoke(0, ["--search", "Hidden Valley"], body=valley)["meta"]["listed"] == 24
    contact = '<p>Check the schedule by freephoning <a href="tel:0800000000">0800 000 000</a></p>'
    with_phone = BODY.replace("</h2>", "</h2>" + contact, 1)
    assert invoke(0, body=with_phone)["meta"]["schedule_phone"] == "0800 000 000"
    for bad in (with_phone.replace("tel:0800", "tel:0900"), with_phone.replace("<p>Check", "<p hidden>Check"),
                BODY.replace("Regular clinics</h2>", "Regular clinics</h2>" + contact)):
        assert "schedule_phone" not in invoke(0, body=bad)["meta"]
    for replacement in ("<td>Oddville</td>", "<td><del>Oddville</del></td><td>Hall</td>",
                        "<td>Oddville</th><td>Hall</td>",
                        "<td hidden>Oddville</td><td>Hall</td>", "<td></td><td>Hall</td>"):
        page = BODY.replace("<td>Two</td><td>Site TBC</td>", replacement, 1)
        data = invoke(0, body=page)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 23
        assert meta["skipped"][0] in data["warnings"][0] and "Auckland" in meta["skipped"][0]
        assert ("Oddville" if "Oddville" in replacement else "unknown community") in meta["skipped"][0]
        invoke(6, ["--search", "Oddville"], body=page)
    invoke(6, body=BODY.replace("<table ", "<table hidden ", 1))
    invoke(6, body=BODY.replace("<strong>2025", "<strong hidden>2025", 1))
    invoke(6, body=BODY.replace("</tbody>", "Offline</tbody>", 1))
    commented = BODY.replace("<tr><td>Two", "<!--<tr><td>Old site</td><td>Hall</td><td>TBC</td></tr>--><tr><td>Two")
    assert invoke(0, body=commented)["meta"]["listed"] == 24
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(with_phone.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as output:
        assert cli.main(["--search", "Two"]) == 0
    assert "Mobile schedule enquiries 0800 000 000" in output.getvalue()
    invoke(6, body=BODY.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>'))
    invoke(0, body=BODY.replace("</html>", '<link rel="next-door" href="?start=10"></html>'))
    fixture()
    locations = BODY.replace("Example Hall", "Women’s Centre")
    for term in ("Women's Centre", "Womenʼs Centre"):
        assert invoke(0, ["--search", term], body=locations)["results"][0]["location"] == "Women’s Centre"
    result = invoke(0, ["--search", "one"])
    assert result["meta"]["paging_complete"] and result["meta"]["listed"] == 24
    assert len(result["results"]) == 8 and result["results"][0]["year_headings"] == ["2024", "2025"]
    assert result["results"][0]["windows"][0]["past"]
    assert invoke(0, ["--search", "Two"])["results"][0]["windows"][0]["start"] is None
    short = invoke(0, body=BODY.replace("12 January", "12 Jan"))
    assert short["results"][0]["windows"][0]["end"] == "2025-01-12"
    for old, new in (("12 January", "32 January"), ("2024 to", "2026 to"), ("2025 - TBC", "2025")):
        data = invoke(0, body=BODY.replace(old, new))
        assert data["warnings"] and len(data["results"]) == 24
        assert data["results"][0 if "TBC" not in old else 1]["windows"][0]["past"] is None
    assert invoke(0, ["--search", "Three"], BODY.replace("Example Hall", ""))["warnings"]
    for old, new in (("</html>", ""), ("2026", "2099"), ("Location", "Venue"),
                     ("Midland", "Central"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--search", " "], ["--search", "unlisted"]):
        invoke(2, args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_empty():
    import re
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", BODY, flags=re.S)
    invoke(0, redirect="/")
    invoke(6, redirect="/archive")
    invoke(6, body=empty)
    one = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", BODY, count=1, flags=re.S)
    partial = invoke(0, body=one)
    assert partial["meta"]["partial"] and len(partial["results"]) == 21
    assert "Auckland" in partial["warnings"][0]
    assert invoke(0, ["--search", "Waitemata"], body=one)["results"]
    invoke(6, ["--search", "Auckland"], body=one)
    invoke(6, body=one.replace("<tbody></tbody>", "<tbody>Error</tbody>"))
    invoke(6, body=empty.replace("</html>", "<a rel='next'></a></html>"))
    invoke(6, body=empty.replace("</tbody>", "Error</tbody>"))


if __name__ == "__main__":
    check_empty()
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
