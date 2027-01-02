#!/usr/bin/env python3
"""Offline contract and parser checks."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from smoke_test import check_fixture  # noqa: E402
from testkit import ask, call, check_failures, fixture  # noqa: E402


def check():
    check_fixture()
    page = fixture("journal.html")

    def go(*args, text=page, expected=0, **options):
        return ask(args, {cli.PAGE: text}, expected, **options)

    nearest = go("next")
    assert [r["journal"] for r in nearest["results"]] == [1771] and nearest["meta"]["truncated"]
    assert nearest["meta"]["scheduled_issues"] == 4 and nearest["meta"]["latest_data"] == "2026-12-18"
    assert [r["journal"] for r in go("next", "--count", "9")["results"]] == [1771, 1772, 1773, 1774]
    # On the day an issue is due it is no longer "next", and it is only published once a document is linked.
    due = go("next", today="2027-01-29")
    assert due["results"][0]["journal"] == 1772
    # ... but the answer must say that one is due today, or the reader skips a whole month.
    assert "Journal 1771 is due today, 29 January 2027" in due["meta"]["notes"][0] and "no document" in due["meta"]["notes"][0]
    assert "already links" in go("next", today="2026-12-18")["meta"]["notes"][0]
    assert not any("due today" in n for n in nearest["meta"]["notes"])
    assert go("issue", "1771", today="2027-01-29")["results"][0]["state"] == "date passed"
    assert go("issue", "1771", today="2027-01-28")["results"][0]["state"] == "scheduled"
    # A calendar that has run out is an error, not "no more Journals".
    assert "ends on 2027-04-30" in go("next", today="2027-05-01", expected=6)["error"]["message"]

    assert go("issue", "1770")["results"][0]["document_url"].endswith("/1770-iponz-information.pdf")
    assert [r["journal"] for r in go("year", "2027")["results"]] == [1771, 1772, 1773, 1774]
    assert [r["journal"] for r in go("documents")["results"]] == [1770, 1769, 1768, 1767, 1766, 1765]
    code, out, _, _ = call(["issue", "1683"], {cli.PAGE: page}, as_json=False)
    assert code == 0 and "'3 January 2019'" in out and "misprint" in out
    assert "1598 to 1774" in go("issue", "1775", expected=2)["error"]["message"]
    for bad in (["issue", "abc"], ["issue"], ["year", "2011"], ["year", "27"], ["next", "--count", "0"], ["next", "--count", ""]):
        go(*bad, expected=2)

    # A row that cannot be read is skipped and named. Asking for that very issue is an error.
    odd = page.replace("29 January 2027", "late January")
    assert odd != page
    partial = go("next", text=odd)
    assert partial["results"][0]["journal"] == 1772 and "Journal 1771" in partial["meta"]["skipped"][0]
    assert "late January" in go("issue", "1771", text=odd, expected=6)["error"]["message"]
    blank = go("issue", "1771", text=page.replace("3 May 2027", ""))["results"][0]
    assert blank["registration_date"] is None and blank["registration_problem"] and blank["publication_date"] == "2027-01-29"
    row = next("<tr" + r.split("</tr>")[0] + "</tr>" for r in page.split("<tr") if "29 January 2027" in r)
    twice = page.replace(row, row + row.replace("29 January", "28 January"))
    assert "listed twice" in go("next", text=twice)["meta"]["skipped"][0]
    assert not go("next", text=page.replace(row, row + row))["meta"]["partial"]
    link = go("documents", text=page.replace("December 2026 - Journal 1770", "Latest Journal"))
    assert "Latest Journal" in link["meta"]["skipped"][0] and len(link["results"]) == 5
    go("documents", text=page.replace("/assets/pdf/journal/", "/other/"), expected=6)

    for text in (page.replace("Publication date", "Issued"), page.replace("<table", "<div"), page[:-30]):
        go("next", text=text, expected=6)
    check_failures(["next"], {cli.PAGE: page}, cli.PAGE)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["parser", "partial", "errors"])
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
