#!/usr/bin/env python3
"""Contract and parser checks without network access, on two real quarters' tables."""
import json
from datetime import date

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

Q3 = cli.INDEX + "quarter-three-cyber-security-insights-2026/"
Q1 = cli.INDEX + "quarter-one-cyber-security-insights-2025/"
D3, D1 = Q3 + "data-landscape-a-closer-look-at-our-numbers-2/", Q1 + "data-landscape-a-closer-look-at-our-numbers/"
SITE = {cli.INDEX: fixture("index.html"), Q3: fixture("report-2026-q3.html"), D3: fixture("data-2026-q3.html"), Q1: fixture("report-2025-q1.html"), D1: fixture("data-2025-q1.html")}


def ask(*args, change=None, today=date(2026, 12, 30), **kw):
    return invoke(*args, replies={**SITE, **(change or {})}, today=today, **kw)


def edit(old, new, page=D3, times=1):
    markup = SITE[page].decode()
    assert old in markup, old
    return {page: markup.replace(old, new, times)}


def check_summary() -> None:
    answer = ask("summary")
    row = answer["results"][0]
    assert (row["quarter"], row["incidents"], row["direct_financial_loss"]) == ("2026-Q3", 1694, "$5.9M") and answer["meta"]["latest_data"] == "2026-09-30"
    assert row["handled_by_or_referred_to"] == {"NCSC": 974, "New Zealand Police": 436, "New Zealand Telecommunications Forum (TCF)": 94,
                                                "Department of Internal Affairs (DIA)": 27, "Commerce Commission": 6, "NetSafe": 1}
    assert row["incidents_with_each_type_of_loss"]["Data loss"] == "92" and "1,515 reports did not require specialist" in answer["meta"]["population"]
    assert answer["meta"]["source_url"] == D3 and "warnings" not in answer["meta"]
    older = ask("summary", "--quarter", "Q1 2025")["results"][0]  # its section list is inside a <template>
    assert older["quarter"] == "2025-Q1" and older["incidents"] == 1292 and older["incidents_with_each_type_of_loss"]["Technical damage"] == "<10"


def check_history() -> None:
    answer = ask("history")
    rows = {r["quarter"]: r for r in answer["results"]}
    assert len(rows) == 8 and list(rows)[0] == "2026-Q3" and rows["2025-Q3"]["direct_financial_loss"] == "$12.4M"
    assert rows["2025-Q1"]["incidents"] == 1369 and "restated" in answer["meta"]["revised"]  # 1,292 in its own report


def check_breakdowns() -> None:
    def values(by, *more):
        return {tuple(r.values())[0]: tuple(r.values())[1] for r in ask("breakdown", by, *more)["results"]}
    kinds = values("category")
    assert kinds["Scams and fraud"] == 398 and kinds["Phishing and credential harvesting"] == 511 and sum(kinds.values()) == 1515
    assert values("individuals")["Scams and fraud"] == 372 and values("organisations")["Scams and fraud"] == 15
    assert values("age")["65 and over"] == 176 and values("loss-by-age") == {
        "Under 18": "<$10,000", "18 to 24": "$40,000", "25 to 34": "$1,440,000", "35 to 44": "$880,000", "45 to 54": "$430,000", "55 to 64": "$250,000", "65 and over": "$2,060,000"}
    assert values("loss-size")["100,000 and over"] == 13 and len(values("sector")) == 17
    assert "894 (73%) provided their date of birth" in ask("breakdown", "age")["meta"]["about"]
    assert values("loss-by-age", "--quarter", "2025-Q1")["65 and over"] == "$1,180,000"  # that column is headed "Number of reports"
    assert values("scam-type", "--quarter", "2025-Q1")["Buying, selling or donating goods"] == 208
    assert "It has: category, individuals" in ask("breakdown", "scam-type", expected=7)["error"]["message"]


def check_quarters() -> None:
    rows = ask("quarters")["results"]
    assert len(rows) == 15 and rows[0]["quarter"] == "2026-Q3" and rows[2] == {
        "quarter": "2026-Q1", "quarter_ended": "2026-03-31", "tables_readable": True, "url": cli.INDEX + "quarter-one-cyber-security-insights-2/"}
    assert [r["quarter"] for r in rows if not r["tables_readable"]] == ["2024-Q1", "2023-Q4", "2023-Q3", "2023-Q2", "2023-Q1"]


def check_faults() -> None:
    few = ask("breakdown", "category", change=edit(">8<", ">&lt;10<"))
    assert {"type": "Ransomware", "reports": None, "as_published": "<10"} in few["results"] and "partial" not in few["meta"]
    assert "warnings" not in few["meta"]  # a suppressed count is not zero
    mismatch = ask("breakdown", "category", change=edit(">398<", ">576<"))
    assert "does not match" in mismatch["meta"]["warnings"][0]
    odd = ask("breakdown", "category", change=edit(">398<", ">n/a<"))
    assert odd["meta"]["partial"] and len(odd["results"]) == 10 and any("Scams and fraud n/a" in w for w in odd["meta"]["warnings"])
    gap = ask("history", change=edit(">1249<", "><"))
    assert gap["meta"]["partial"] and next(r for r in gap["results"] if r["quarter"] == "2025-Q3")["incidents"] is None
    assert "its table gives 1700" in ask("summary", change=edit(">1694<", ">1700<"))["meta"]["warnings"][0]
    ask("summary", change=edit("&nbsp;September 2026", "&nbsp;September 2025"), expected=6)
    ask("history", change=edit("Loss value", "Value"), expected=6)
    ask("summary", change={Q3: SITE[Q3].decode().replace("our-numbers", "figures")}, expected=6)
    assert "ended 276 days ago" in ask("history", today=date(2027, 7, 3))["meta"]["warnings"][0]


def check_input() -> None:
    for args in (("summary", "--quarter", "last"), ("summary", "--quarter", "2026-Q4"), ("summary", "--quarter", "2026-Q5"), ("breakdown", "region"), ("breakdown",), ()):
        ask(*args, expected=2)
    old = cli.INDEX + "quarter-one-cyber-security-insights-2024/"
    ask("summary", "--quarter", "2024-Q1", change={old: "<!DOCTYPE html><html><head><title>Q1</title></head><body><p>Report</p></body></html>"}, expected=7)
    check_failures(cli.INDEX, "quarters")
    ask("summary", change={D3: base.nzfetch.Blocked("HTTP 403")}, expected=4)


def check_regression() -> None:
    ask("quarters", change=edit("Quarter Three Cyber Security Insights 2026", "Quarter 3 Cyber Security Insights 2026", cli.INDEX), expected=6)
    ask("summary", change=edit("1,694 incidents", "1,69 incidents"), expected=6)
    gap = ask("history", change=edit("<td>1249</td>", ""))
    assert gap["meta"]["partial"] and gap["meta"]["warnings"] and gap["meta"]["skipped"] == 1
    missing = ask("summary", change=edit("<td>$5.9M</td>", ""))
    assert missing["meta"]["partial"] and missing["results"][0]["direct_financial_loss"] is None
    odd = ask("breakdown", "category", change=edit("<td>398</td>", ""))
    assert len(odd["results"]) == 10 and odd["meta"]["partial"]
    blank = ask("breakdown", "category", change=edit("<td>398</td>", "<td>398</td></tr><tr>"))
    assert blank["meta"]["partial"]
    small = ask("breakdown", "loss-by-age", change=edit("&lt;$10,000", "&lt;10,000"))
    assert small["results"][0]["loss"] == "<$10,000"
    assert ask("summary", change=edit("Data loss: 92 incidents", ""))["meta"]["partial"]


def check_all() -> None:
    check_regression()
    for check in (check_summary, check_history, check_breakdowns, check_quarters, check_faults, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
