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
    page = fixture("timeframes.html")

    def show(*args, text=page, expected=0, **options):
        return ask(["show", *args], {cli.PAGE: text}, expected, **options)

    assert show()["meta"]["total"] == 39 and show()["meta"]["latest_data"] == "2026-10-22"
    for wording in ("trade-mark", "Trade Marks", "trademark"):
        assert {r["right"] for r in show(wording)["results"]} == {"trade-mark"}
    assert [r["value"] for r in show("patent", "--find", "MECHANICAL")["results"]] == [17]
    assert len(show("--find", "maori")["results"]) == 1
    none = show("design", "--find", "zebra")
    assert none["results"] == [] and not none["meta"]["partial"] and none["meta"]["total"] == 6
    code, out, _, _ = call(["show", "design", "--find", "zebra"], {cli.PAGE: page}, as_json=False)
    assert code == 0 and "Nothing on the timeframes page matches 'zebra'" in out
    _, out, _, _ = call(["show", "trade-mark"], {cli.PAGE: page}, as_json=False)
    assert "submitted up to 2026-10-07 (stated for December)" in out and "international registrations designating" in out
    for bad in (["copyright"], ["patent", "--find", ""], ["patent", "--find", "!!"]):
        show(*bad, expected=2)

    # A box left over from last month is flagged. Other rights are not affected by it.
    assert any("may be out of date" in n for n in show("trade-mark", today="2027-01-04")["meta"]["notes"])
    assert not any("out of date" in n for n in show("patent", today="2027-01-04")["meta"]["notes"])
    assert any("now January" in n for n in show("trade-mark", today="2027-01-01")["meta"]["notes"])

    # One entry that cannot be read is skipped and named, and only for the right it belongs to.
    odd = page.replace("<td>28 months</td>", "<td>to be advised</td>")
    partial = show("patent", text=odd)
    assert "to be advised" in partial["meta"]["skipped"][0]
    assert len([r for r in partial["results"] if "technology_class" in r]) == 3
    assert not show("design", text=odd)["meta"]["partial"]
    lost = show("trade-mark", text=page.replace("submitted up to", "received by"))
    assert "queue" in lost["meta"]["skipped"][0] and all(r["kind"] != "queue" for r in lost["results"])
    two = show("design", text=page.replace("within 30 working days", "within 30 or 40 working days, or 2 months"))
    assert "2 lengths of time" in two["meta"]["skipped"][0]
    ranged = show("design", "--find", "initial", text=page.replace("within 30 working days", "within 30 to 40 working days"))
    assert (ranged["results"][0]["value"], ranged["results"][0]["value_to"]) == (30, 40)
    stray = page.replace("<h2>Trade Marks</h2>", "<p>Copyright within 9 months</p><h2>Trade Marks</h2>")
    assert "outside a known section" in show("patent", text=stray)["meta"]["skipped"][0]

    for text in (page.replace("<h2>Designs</h2>", "<h2>Something</h2>"), page.replace("content-wrapper", "other"), page[:-30]):
        show(text=text, expected=6)
    check_failures(["show"], {cli.PAGE: page}, cli.PAGE)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["parser", "partial", "errors"])
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
