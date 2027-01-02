#!/usr/bin/env python3
"""Offline checks on a saved copy of the page, then two live requests."""
from __future__ import annotations

from unittest.mock import patch

import cli
import runtime
from check_tools import FIXTURES, failures, invoke, live

PAGE = (FIXTURES / "medical-alarms.html").read_text(encoding="utf-8")


def ask(page: str, *args):
    with patch.object(runtime.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        return invoke(cli, *args)


def check_fixture() -> None:
    code, data = ask(PAGE, "prices")
    rows = {row["supplier"]: row for row in data["results"]}
    assert code == 0 and len(rows) == 4 and data["meta"]["latest_data"] == "2026-10-15" and not data["meta"]["partial"]
    adt, freedom = rows["ADT Security Ltd"], rows["Freedom Medical Alarms"]
    assert adt["prices"] == {"in-home": {"one_alarm": 16.72, "extra_alarm_same_address": 14.07},
                             "anywhere": {"one_alarm": 27.32, "extra_alarm_same_address": 15.13}}
    assert adt["phone"] == "0800 111 238" and "link goes to" in data["meta"]["notes"][1]
    assert freedom["prices"]["in-home"]["extra_alarm_same_address"] == 0.0  # a real price, not a missing one

    code, data = ask(PAGE, "prices", "--supplier", "st john", "--type", "anywhere")
    row, = data["results"]
    assert row["prices"] == {"anywhere": {"one_alarm": 27.1, "extra_alarm_same_address": 18.13}}
    assert len(data["meta"]["notes"]) == 1
    for bad in (["--supplier", "Securely"], ["--supplier", ""], ["--type", "mobile"]):
        assert ask(PAGE, "prices", *bad)[0] == 2

    code, data = ask(PAGE, "rules")
    said = {section["section"]: section["text"] for section in data["results"]}
    assert "- buying a medical alarm (one-off cost)" in said["What you can get: We don't pay for:"]
    assert "Single 18+ years | $870" in said["Who can get it: Disability Allowance income limits"]
    assert not any("16.72" in line for text in said.values() for line in text)

    # An unreadable price is null and named, never zero. A supplier in one table only is kept.
    code, data = ask(PAGE.replace("$27.32", "Call us"), "prices")
    assert code == 0 and data["meta"]["partial"] and data["results"][0]["prices"]["anywhere"]["one_alarm"] is None
    assert data["meta"]["skipped"][0]["record"] == "ADT Security Ltd, anywhere, one_alarm"
    renamed = PAGE.replace("<td>&nbsp;St John Medical Alarms</td>", "<td>New Alarms</td>", 1)
    code, data = ask(renamed, "prices")
    assert len(data["results"]) == 5 and data["meta"]["partial"]

    # Swapped headings, a lost table or a lost date must not produce prices.
    for page in (PAGE.replace("'In-home' medical alarm, price per week", "Prices"), PAGE.replace("One alarm", "Buy"),
                 PAGE.replace("Updated on", "On"), PAGE.replace("Phone number", "Fax"), PAGE.replace("</html>", ""),
                 PAGE.replace("$", "NZD "), "<html><body><main><h1>Sorry</h1></main></body></html>"):
        assert ask(page, "prices")[0] == 6
    failures(cli, "prices")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: both price tables, zero prices, contacts, rules and failures")

    def prices(data):
        assert len(data["results"]) >= 2 and data["meta"]["latest_data"] >= "2026-10-15"
        assert all(5 < row["prices"]["in-home"]["one_alarm"] < 100 for row in data["results"])

    ok = live(cli, "prices", ["prices", "--type", "in-home"], prices)
    ok &= live(cli, "rules", ["rules"], lambda data: [data["results"][0]["text"][0]])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
