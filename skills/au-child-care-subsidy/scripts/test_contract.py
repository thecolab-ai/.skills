#!/usr/bin/env python3
"""Offline source and repository checks."""
from datetime import date, datetime
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures
from contract_test import audit_skill


def lookup(name, page=PAGE, final=cli.URL):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
        clock.now.return_value = datetime(2026, 12, 24)
        return cli.lookup(["--table", name])


def tests():
    for extra in ("<title>503 Service Unavailable</title>", '<link REL = "next" href="?page=2">'):
        assert lookup("standard", extra + PAGE)["error"]["code"] == 6
    # A reversed middle band would leave two overlapping, contradictory rates.
    overlap = PAGE.replace("$538,520", "$38,520")
    assert lookup("standard", overlap)["error"]["code"] == 6
    removed = PAGE.replace("do not need", "do <del>not</del> need")
    assert lookup("younger", removed)["error"]["code"] == 6
    old = PAGE.replace("October 2026", "October 2025")
    assert cli.parse(old, date(2026, 12, 24), ["standard"])[2] == "2025-10-09"
    assert lookup("standard", final=cli.URL + "?old")["error"]["code"] == 6
    assert lookup("“Hōurly–rate caps”", PAGE.replace("2026–27", "2026-27"))["results"] == lookup("caps")["results"]
    assert lookup("CCS rates")["results"] == lookup("standard")["results"]
    rules = lookup("Rates for second and younger children", PAGE.replace("’", "'"))["meta"]["younger_conditions"]
    assert "same service" in rules and "two separate income tests" in rules and "‘higher rate child’" in rules
    assert lookup("younger", PAGE.replace("do not need", "need"))["error"]["code"] == 6

    for key, old, new, positions in [
        ("standard", "$88,520", "$88,521", [1, 2]),
        ("standard", "90%", "9%", [1]),
        ("younger", "95%", "", [1]),
        ("younger", "$370,727", "$70,727", [5, 6]),
        ("younger", "$3,000", "$300", [2]),
        ("younger", "80%", "<del>80%</del>", [3]),
    ]:
        data = lookup(key, PAGE.replace(old, new, 1))
        assert data["meta"]["skipped_tables_or_care_types"] == [f"{key} row {i}" for i in positions]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == len(positions)
        assert data["results"] == [r for i, r in enumerate(lookup(key)["results"], 1) if i not in positions]
    assert lookup("standard", PAGE.replace("%", "?"))["error"]["code"] == 6
    row = "<tr><td>Family Day Care</td><td>$14.08</td><td>$14.08</td></tr>"
    for replacement in ("", row.replace("$14.08", "<del>$14.08</del>")):
        data = lookup("caps", PAGE.replace(row, replacement))
        assert data["meta"]["skipped_tables_or_care_types"] == ["Family Day Care"]
        assert len(data["results"]) == 3
    duplicate = lookup("caps", PAGE.replace(row, row * 2))
    assert duplicate["meta"]["skipped_tables_or_care_types"] == ["Family Day Care row 3", "Family Day Care row 4"]
    extra = lookup("caps", PAGE.replace(row, row + "<tr></tr>"))
    assert extra["meta"]["skipped_tables_or_care_types"] == ["caps row 4"]
    assert len(extra["results"]) == 4
    data = lookup("caps", PAGE.replace("Family Day Care", "Other"))
    assert data["meta"]["skipped_tables_or_care_types"] == ["Family Day Care", "caps row 3 (Other)"]


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    tests()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
