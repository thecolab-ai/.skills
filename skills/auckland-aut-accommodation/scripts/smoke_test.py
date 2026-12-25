#!/usr/bin/env python3
"""Check a trimmed AUT table structure, failure cases and live fees."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli


def table(headings, rows):
    head = "".join(f'<th id="c{i}"><p><strong>{name}</strong></p></th>' for i, name in enumerate(headings))
    body = ""
    for row in rows:
        cells = "".join(f'<td headers="c{i}"><p>{value}</p></td>' for i, value in enumerate(row))
        body += "<tr>" + cells + "</tr>"
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(sample.read_text(encoding="utf-8"))
    rooms = table(["Agreement", "Dates", "Weekly rate", "Total"], values["rooms"])
    fees = table(["Fee", "Amount", "Notes"], values["other"])
    page = '<html>"dateModified": "2026-10-10T12:00:00+13:00"<h1>Fees for AUT student accommodation</h1>'
    for campus in ("City", "North"):
        page += (f'<h2 id="{campus.lower()}">What are the fees for AUT {campus} Campus accommodation?</h2>'
                 f'<h3>2027 room fees (sample only)</h3>{rooms}<h3>Other fees</h3>{fees}<h3>Payment options</h3>')
    page += "</html>"

    def check(code, body=page, args=(), year=2026):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", side_effect=[body]):
            clock.now.return_value = datetime(year, 12, 12, tzinfo=cli.NZ)
            doc = cli.lookup([*args, "--json"])
        assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"] == cli.URL
        assert doc.get("error", {}).get("code", 0) == code, doc
        return doc

    doc = check(0)
    assert len(doc["results"]) == 10 and not doc["meta"]["partial"]
    result = check(0, args=["--campus", "north"])["results"]
    assert len(result) == 5 and all(r["campus"] == "north" for r in result)
    assert result[0]["weekly_rate"] == "NZ$123" and result[0]["total"] == "NZ$1,353"
    assert result[0]["name"].endswith("(limited)") and "Semester 2:" in result[1]["dates"]
    assert result[2]["amount"].endswith("NZ$35 for two") and result[3]["notes"] == "Apply separately"
    assert result[4]["amount"] == "Varies"
    for old, new in (("NZ$123", ""), ("NZ$123", "<del>NZ$123</del>"), ("NZ$123", "NZ$1,23"),
                     ('headers="c3"', 'headers="c2"'), ("<td ", "<td hidden "), ("NZ$123", "US$123"),
                     ("NZ$123", '<em style="text-decoration:line-through">NZ$123</em>')):
        m = check(0, page.replace(old, new, 1))["meta"]
        assert m["returned"] == 9 and m["partial"] and m["skipped_count"] == 1 and "city room row 1" in m["skipped"][0]
    for old, new in (("NZ$35", "NZ$"), ("NZ$35", "NZ$3,5"), ("NZ$19", "NZ$1..9"),
                     ("NZ$19", "NZ$19.1"), ("NZ$35", "$35"), ("NZ$35", "NZ$35.123")):
        failed = check(0, page.replace(old, new, 1))["meta"]
        assert failed["partial"] and failed["skipped"] == ["city other row 1 Activity"], failed
        assert failed["returned"] == 9
    for old, new in (("18 May", "31 Feb"), ("2 Mar", "31 Apr"), ("8 Oct", "29 Feb"),
                     ("8 Oct", "1 Jan"), ("3 May", "3 Mar 2028"), ("Semester 2:", "Semester 1:")):
        failed = check(0, page.replace(old, new, 1))["meta"]
        assert failed["partial"] and failed["returned"] == 9 and failed["skipped"][0].startswith("city room")
    annual = page.replace("2 Mar – 18 May 2027", "4 Feb 2027 – 3 Feb 2028")
    assert not check(0, annual)["meta"]["partial"]
    assert not check(0, page.replace("NZ$19", "NZ$0.00"))["meta"]["partial"]
    assert check(0, page.replace("Weekly rate", "Deposit", 1))["meta"]["returned"] == 8
    assert check(0, page.replace("Storage", "Activity", 1))["meta"]["skipped_count"] == 2
    assert check(0, year=2028)["meta"]["warnings"]
    for args in (["--campus", ""], ["--campus", "south"], ["--page", "2"]):
        check(2, args=args)
    for bad in ("", page[:-10], page[:-7] + '<a class="next" href="?p=2">2</a></html>', page.replace("2026", "2039"), page.replace("dateModified", "published"),
                page.replace("room fees", "deposits"), page.replace("</html>", '<a rel="next"></a></html>')):
        check(6, bad)
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    assert check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture AUT room rates, additional fees and failures")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["room_count"] and data["meta"]["other_count"]
        print("[PASS] live AUT fee rows", data["meta"]["returned"], data["meta"]["skipped"])
