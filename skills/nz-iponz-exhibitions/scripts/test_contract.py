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
    page = fixture("exhibitions.html")

    def go(*args, text=page, expected=0):
        return ask(args, {cli.PAGE: text}, expected)

    assert [r["event"] for r in go("search", "FIELDAYS")["results"]] == ["Fieldays 2027", "Fieldays 2026"]
    assert len(go("search", "field", "days")["results"]) == 8
    assert [r["journal"] for r in go("search", "--location", "gore")["results"]] == [1466]
    assert [r["event"] for r in go("search", "--journal", "1767")["results"]] == ["Buildathon"]
    year = go("search", "--event-year", "2018")
    assert [r["event_dates"] for r in year["results"]] == ["26-Oct-18"]
    # An entry whose year is misprinted cannot be ruled in or out, so it is named.
    assert year["meta"]["partial"] and "10-11 August 205" in year["meta"]["skipped"][0]
    assert not go("search", "fieldays", "--event-year", "2027")["meta"]["partial"]
    top = go("recent", "--limit", "2")
    assert top["meta"]["truncated"] and top["meta"]["matched"] == 13 and len(top["results"]) == 2
    assert not go("recent", "--limit", "13")["meta"]["truncated"]

    none = go("search", "zebra")
    assert none["results"] == [] and none["meta"]["matched"] == 0 and none["meta"]["listed"] == 13 and not none["meta"]["partial"]
    code, out, _, _ = call(["search", "zebra"], {cli.PAGE: page}, as_json=False)
    assert code == 0 and "0 of 13 entries match" in out and "settles no legal question" in out
    assert go("search", "--journal", "1700")["results"] == []
    for bad in (["search"], ["search", ""], ["search", "--journal", "9"], ["search", "--event-year", "27"],
                ["search", "--location", "-"], ["recent", "--limit", "0"]):
        go(*bad, expected=2)

    # Odd rows do not stop the answer. A blank field is null, a broken row is skipped and named.
    blank = go("search", "buildathon", text=page.replace(">1767<", "><"))
    assert blank["results"][0]["journal"] is None and any("blank or unreadable" in n for n in blank["meta"]["notes"])
    undated = go("search", "buildathon", text=page.replace("25 September 2026</td>", "soon</td>"))
    assert undated["results"][0]["publication_date"] is None and undated["results"][0]["publication_text"] == "soon"
    broken = go("recent", text=page.replace("Buildathon", ""))
    assert "table row 2" in broken["meta"]["skipped"][0] and broken["meta"]["listed"] == 12

    # One Journal issue has one publication date. IPONZ's list gives issue 1526 two, so that is said, for that issue only.
    row = next("<tr" + r.split("</tr>")[0] + "</tr>" for r in page.split("<tr") if "Buildathon" in r)
    clash = page.replace(row, row + row.replace("Buildathon", "AgFest").replace("25 September 2026</td>", "26 May 2026</td>"))
    dated = go("search", "agfest", text=clash)["meta"]["notes"]
    assert any("Journal 1767 more than one publication date (2026-05-26, 2026-09-25)" in n for n in dated)
    assert not any("misprint" in n for n in go("search", "fieldays", text=clash)["meta"]["notes"])

    for text in (page.replace("Event name", "Title"), page.replace("<table", "<div"), page[:-30], page[:page.index("Buildathon")]):
        go("recent", text=text, expected=6)
    check_failures(["search", "fieldays"], {cli.PAGE: page}, cli.PAGE)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["parser", "partial", "errors"])
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
