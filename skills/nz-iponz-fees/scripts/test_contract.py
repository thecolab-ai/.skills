#!/usr/bin/env python3
"""Offline contract and parser checks."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
import runtime  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from smoke_test import check_fixture  # noqa: E402
from testkit import ask, call, check_failures, fixture  # noqa: E402


def check():
    check_fixture()
    good = {url: fixture(kind + ".html") for kind, url in cli.PAGES.items()}
    marks, patents, designs = cli.PAGES.values()

    def show(*args, expected=0, **changed):
        return ask(["show", *args], {**good, **changed.get("pages", {})}, expected)

    every = show()
    assert len(every["results"]) == 45 and every["asked"] == list(cli.PAGES.values()) and every["meta"]["currency"] == "NZD"
    assert every["meta"]["latest_data"] == "2026-12-01"
    for wording in ("trade-mark", "Trade Marks", "trademark"):
        only = show(wording)
        assert only["asked"] == [marks] and only["meta"]["source_url"] == marks and len(only["results"]) == 10
    assert [r["nzd"] for r in show("--find", "trademark renewal")["results"]] == [200]
    assert [r["nzd"] for r in show("patent", "--find", "10th year")["results"]] == [450]
    # Every line is a fee, so asking for the "application fee" must not lose the ones that do not say the word.
    assert [r["nzd"] for r in show("trade-mark", "--find", "application fee")["results"]] == [100, 70, 50, 100, 350, 350]
    assert [r["nzd"] for r in show("trade-mark", "--find", "renewal fees")["results"]] == [200]
    pct = show("patent", "--find", "PCT")["results"]
    assert len(pct) == 12 and {"International fee", "Transmittal fee", "PCT - Entry into national phase"} <= {r["item"] for r in pct}
    assert "latest_data" not in show("design")["meta"] and show("design")["meta"]["notes"]
    none = show("design", "--find", "zebra")
    assert none["results"] == [] and none["meta"]["total"] == 6 and not none["meta"]["partial"]
    code, out, _, _ = call(["show", "design", "--find", "zebra"], good, as_json=False)
    assert code == 0 and "No fee on the pages read matches 'zebra'" in out
    _, out, _, _ = call(["show", "patent"], good, as_json=False)
    assert "$120 for each 5th claim over 25" in out and "GST (15%) applies" in out and "a reduction, not a charge" in out
    for bad in (["copyright"], ["design", "--find", ""], ["design", "--find", "?"]):
        show(*bad, expected=2)

    # One odd amount is skipped and named. The others are still returned.
    odd = {designs: good[designs].replace("<td>$200</td>", "<td>On application</td>")}
    partial = show("design", pages=odd)
    assert len(partial["results"]) == 5 and "On application" in partial["meta"]["skipped"][0]
    headed = show("patent", pages={patents: good[patents].replace("(excluding GST)", "(including GST)", 1)})
    assert "Application: table headings changed" in headed["meta"]["skipped"][0]
    assert all(r["section"] != "Application" for r in headed["results"])
    # One page down: the other two are returned and the gap is named.
    show("--find", "PCT", pages={patents: runtime.nzfetch.FetchError("timed out")}, expected=5)
    down = show(pages={patents: runtime.nzfetch.FetchError("timed out")})
    assert len(down["results"]) == 16 and "all patent fees: timed out" in down["meta"]["skipped"][0]

    for text in (good[designs].replace("do not include GST", "include GST"), good[designs].replace("<table", "<div"), good[designs][:-30]):
        show("design", pages={designs: text}, expected=6)
    check_failures(["show", "design"], good, designs)
    refused = runtime.nzfetch.Blocked("HTTP 403")
    show(pages={marks: refused, patents: refused, designs: refused}, expected=4)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["parser", "partial", "errors"])
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
