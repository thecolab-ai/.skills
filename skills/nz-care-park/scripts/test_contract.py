#!/usr/bin/env python3
"""Check rate and finder completeness offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, FINDER, PARK, fixtures
from contract_test import audit_skill


def check(code=0, args=("sample",), finder=FINDER, park=PARK):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[finder, park]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.INDEX)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    fixtures()
    assert [r["park"] for r in check(args=[])["results"]] == ["sample", "next"]
    data = check()
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 2
    assert data["meta"]["rate_effective_date"] is None and data["meta"]["currency"] == "NZD"
    # Keep one prose-only card, as on Care Park's monthly enquiry pages.
    first = PARK.index('<div class="card cp-stitch-rate-card')
    monthly_card = (ROOT / "tests/fixtures/monthly.html").read_text()
    note = "For convenient, affordable monthly parking, please contact one of our friendly consultants"
    monthly = PARK[:first] + monthly_card + PARK[PARK.index('<div class="cp-stitch-side-stack">'):]
    enquiry = check(park=monthly)
    assert enquiry["results"] == [{"title": "Monthly Parking", "conditions": note, "bands": []}]
    assert enquiry["meta"]["total"] == 1 and enquiry["meta"]["address"] == "11 Test Road"
    assert enquiry["meta"]["opening_text"].startswith("Opening Hours:") and enquiry["meta"]["more_information"]
    check(6, park=monthly.replace(note, "Book / More details"))
    check(6, park=monthly.replace("Monthly Parking", "Night"))
    for replacement in ("<s>$27</s>", ""):
        partial = check(park=PARK.replace("$27", replacement))
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["skipped"][0]["name"] == "Max"
        assert len(partial["results"][0]["bands"]) == 1
    partial = check(park=PARK.replace("$11", "<del>$11</del>"))
    assert partial["meta"]["skipped"][0]["name"] == "Night" and partial["meta"]["total"] == 2
    assert len(partial["results"]) == 1 and partial["results"][0]["title"] == "Casual"
    partial = check(park=PARK.replace('data-label="Online"', 'data-label="Drive-up"', 1))
    assert partial["meta"]["skipped"][0]["name"] == "First hour"
    assert partial["results"][0]["bands"][0]["band"] == "Max"
    check(6, park=PARK.replace("$27", "").replace("Free", "").replace(">-<", "><").replace("$11", ""))
    for marker in ("cp-stitch-rate-title", "cp-stitch-rate-body"):
        partial = check(park=PARK.replace(marker, "unknown", 1))
        assert partial["meta"]["skipped"][0]["name"] == "Casual" and partial["meta"]["total"] == 2
        assert [r["title"] for r in partial["results"]] == ["Night"]
        check(6, park=PARK.replace(marker, "unknown"))
    check(6, finder=FINDER.replace("</html>", "<link rel=next href='more'></html>"))
    for bad in ("", " ", "Sample", "unknown", "../sample"):
        check(2, args=[bad])
    for old, new in (("2</span>", "3</span>"), ("/next/", "/sample/"), ("</html>", ""),
                     ("</html>", '<link rel="next"></html>')):
        assert old in FINDER
        check(6, finder=FINDER.replace(old, new))
    for old, new in (("2026-", "2098-"), ("dateModified", "updated"), ("sample/", "other/"),
                     ("cp-stitch-rate-card", "new"),
                     ("Hours</th>", "Fee</th>"), ("</tr>", ""), ("</table>", ""), ("cp-stitch-info-content", "other")):
        assert old in PARK
        check(6, park=PARK.replace(old, new, 1))
    check(4, finder=cli.nzfetch.Blocked("403"))
    limited = check(4, park=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"
    check(5, park=cli.nzfetch.FetchError("timeout"))


def check_answers():
    deleted = PARK.replace('<tr><td data-label="Hours">Max', '<tr style="text-decoration:line-through"><td data-label="Hours">Max')
    partial = check(park=deleted)
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["name"] == "Max"
    assert [b["band"] for b in partial["results"][0]["bands"]] == ["First hour"]
    check(6, park=PARK.replace("Drive-up</th>", "<s>Drive-up</s></th>"))
    check(6, park=PARK.replace("</tbody>", "<td>$15</td></tbody>"))
    finder = FINDER.replace("12 Test Road", "12 John’s – Ōne Road")
    doc = check(args=["--search", "johns-one"], finder=finder)
    assert doc["meta"]["total"] == 2 and [r["park"] for r in doc["results"]] == ["next"]
    assert check(args=["--search", "SAMPLE"])["results"][0]["park"] == "sample"
    check(2, args=["--search", "Missing"])
    check(2, args=["--search", "’"])
    bad = FINDER.replace("12 Test Road", "")
    doc = check(args=[], finder=bad)
    assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
    assert doc["meta"]["skipped"][0]["name"] == "Next" and doc["meta"]["returned"] == 1
    assert check(finder=bad)["results"][0]["title"] == "Casual"
    assert check(args=[], finder=FINDER.replace("/next/", "/../"))["meta"]["skipped"][0]["name"] == "Next"
    check(6, args=["next"], finder=bad)
    check(6, args=["--search", "next"], finder=bad)
    hours = '<table><tr><td>Monday</td><td colspan="2">24 hours</td></tr></table>'
    assert check(park=PARK.replace("except events", "10 am" + hours))["meta"]["weekly_hours"] == [
        {"day": "Monday", "hours": "24 hours"}]
    broken = check(park=PARK.replace("except events", hours.replace("24 hours", "")))
    assert broken["meta"]["skipped"][0]["name"] == "Monday" and len(broken["results"]) == 2
    out = io.StringIO()
    with redirect_stdout(out):
        cli.show(doc)
    assert "Skipped 1" in out.getvalue() and "Next" in out.getvalue()


def check_empty_listing():
    empty = FINDER.split("<a href=")[0].replace("2</span>", "0</span>") + "</html>"
    check(6, finder=empty)
    check(6, args=[], finder=empty)
    check(6, finder=FINDER.replace("2</span>", "0</span>"))
    panel = (PARK.split('<div class="card cp-stitch-rate-card')[0] + '</div><div class="cp-stitch-side-stack">'
             + PARK.split('<div class="cp-stitch-side-stack">')[1])
    check(6, park=panel)
    check(6, park=PARK.split("<tbody>")[0] + "<tbody></tbody>" + PARK.split("</tbody>")[1])


def check_redirects():
    url = cli.INDEX
    body = FINDER.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url.rstrip("/"))):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "sample/")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty_listing()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    main()
    print("[PASS] finder coverage, rate layout, notices and network failures")
