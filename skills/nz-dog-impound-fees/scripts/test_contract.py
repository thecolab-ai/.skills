#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path
import re

from smoke_test import check_fixtures, FIXTURES, invoke
from contract_test import run_contract_test


def partial_fees(council, page):
    fees = invoke(council, page)["results"]
    for index, replacement in ((0, ""), (2, "$12.25 per hour"), (1, "$12.25</td><td>$13.00"),
                               (1, "<del>$12.25</del>"), (1, '<span hidden>$12.25</span>')):
        row = fees[index]
        data = invoke(council, page.replace(row["fee_nzd"], replacement))
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"][0]["charge"] == row["charge"]
        assert m["total"] == len(fees) and m["returned"] == len(fees) - 1
        assert data["results"] == fees[:index] + fees[index+1:]
    line = next(r for r in re.findall(r"<tr>.*?</tr>", page, re.S) if "$11.25" in r)
    removed = invoke(council, page.replace(line, "<!--" + line + "-->"))
    assert removed["results"] == fees[1:] and removed["meta"]["missing"] == [fees[0]["charge"]]
    invoke(council, page.replace("<tbody>", "<tbody hidden>"), 6)
    invoke(council, page.replace("<table", '<table style="display: none"', 1), 6)
    if "related to dog management" in page:
        unrelated = page.replace("related to dog management", "for stock").replace(
            "Dog sustenance fee per day", "Stock fee unrelated to dog management")
        invoke(council, unrelated, 6)
    duplicate = invoke(council, page.replace(line, line + line.replace("$11.25", "$12.00")))
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"] == fees[1:]
    missing = invoke(council, page.replace(line, ""))
    assert missing["meta"]["partial"] and missing["meta"]["missing"] == [fees[0]["charge"]]
    odd = invoke(council, page.replace(fees[3]["charge"], "Changed fee"))
    assert odd["meta"]["skipped"][0]["charge"] == "Changed fee" and len(odd["results"]) == len(fees) - 1
    invoke(council, re.sub(r"\$[0-9.]+", "TBC", page), 6)


if __name__ == "__main__":
    check_fixtures()
    for council, file in (("Upper–Hutt", "upper"), ("Whángarei", "wdc"), ("tasman", "tas")):
        page = (FIXTURES / (file + ".html")).read_text()
        partial_fees(council, page)
        old = page.replace("2026", "2025").replace("2027", "2026")
        data = invoke(council, old.replace("2025-27", "2025-26"))
        assert "2025" in data["meta"]["latest_data"] and "Current fees unknown" in data["meta"]["conditions"]
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
