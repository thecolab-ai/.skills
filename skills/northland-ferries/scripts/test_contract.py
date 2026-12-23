#!/usr/bin/env python3
"""Offline timetable and fare boundaries for both operator pages."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, route, expected):
    options = {"side_effect": page} if isinstance(page, Exception) else {"return_value": page}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([route, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URLS.get(route, cli.ROOT)
        assert data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        if expected == 2:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return data


def checks():
    bay, hok = fixture()
    passenger, vehicle, ferry = cli.URLS
    check("", "north", 2)
    result = check(hok, ferry, 0)
    assert result["meta"]["timezone"] == "Pacific/Auckland" and result["meta"]["currency"] == "NZD"
    assert result["meta"]["total"] == 1 and result["meta"]["paging_complete"]
    assert any("stale" in item for item in result["meta"]["warnings"])
    north, south = result["results"][0]["directions"]
    assert north["times"]["Weekdays"][0] == "6:05am"
    assert north["times"]["Weekends (and public holidays)"] == north["times"]["Weekdays"][1:]
    assert south["times"]["Weekdays"][6] == "12:00am"
    assert "per axle" in result["results"][0]["fares"][0]["lines"][1]
    row, = check(bay, passenger, 0)["results"]
    assert row["directions"][0]["times"]["Departures"][8] == "2:05pm"
    assert "Waitangi" in row["directions"][1]["notes"][0]
    assert row["fares"][-1]["lines"] == ["$2 (One-way)"] and row["fare_notes"] == ["Test note"]
    assert len(check(bay, vehicle, 0)["results"][0]["fares"]) == 6
    for bad in ("", bay, hok[:-15], hok + hok, hok.replace("2025", "2999"), hok.replace("modified_time", "date"),
                hok.replace("Weekdays", "Every day"), hok.replace("per axle", ""), hok.replace("6:05am", ""),
                hok.replace("7:05am", "29:74am"), hok.replace("<td>&nbsp;</td>", ""),
                hok.replace("One-Way", ""), hok + '<a rel="next">Next</a>'):
        check(bad, ferry, 6)
    for bad in (bay.replace("Waitangi", ""), bay.replace("season", ""), bay.replace("$6 (Return)", ""),
                bay.replace("Paihia -> Russell", "Wrong"), bay.replace("<td>7:05am</td>", "")):
        check(bad, passenger, 6)
    for bad in (bay.replace("Last ferry", ""), bay.replace("Estimated cost only", ""),
                bay.replace("no additional charge", ""), bay.replace("early morning", "")):
        check(bad, vehicle, 6)
    check(cli.nzfetch.Blocked("403"), vehicle, 4)
    check(cli.nzfetch.FetchError("timeout"), ferry, 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, passenger, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["timetables", "fare_conditions", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
