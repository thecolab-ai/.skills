#!/usr/bin/env python3
"""Offline tests on recorded food premises and audits, then the repository contract."""
from datetime import datetime
from pathlib import Path
import re
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

TABLES = fixture("tables.json")
PREMISES, ACTIONS = TABLES
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
THAI = "272.1900.00001420.001"
PIZZA = "272.2016.00003592.001"


def select(path, features, query):
    where = query["where"]
    for group in (part for part in where.split(" AND ") if " LIKE " in part):
        regexes = [re.compile(re.escape(pattern.replace("''", "'")).replace("_", ".").replace("%", ".*"))
                   for pattern in re.findall(r"LIKE '((?:[^']|'')*)'", group)]
        features = [f for f in features
                    if any(r.fullmatch(f["attributes"]["Food_Premise_Name"].upper()) for r in regexes)]
    for column, value in re.findall(r"\b(Status|Account_Number) = '(.*?)'", where):
        features = [f for f in features if f["attributes"][column] == value]
    accounts = re.search(r"Food_Premise_Account_Number IN \((.*?)\)", where)
    if accounts:
        assert "Completed_Date IS NOT NULL" in where and query["orderByFields"].startswith("Completed_Date DESC")
        wanted = re.findall("'(.*?)'", accounts[1])
        features = [f for f in features if f["attributes"]["Food_Premise_Account_Number"] in wanted
                    and f["attributes"]["Completed_Date"] is not None]
        features = sorted(features, key=lambda f: -f["attributes"]["Completed_Date"])
    return features


def service():
    return Service(TABLES, select)


def check():
    code, data = invoke(cli.main, service(), "find", "thai classic")
    assert code == 0 and data["results"] == [{
        "name": "Thai Classic", "account_number": THAI, "registration": "Active", "premise_type": "Eatinghouse",
        "audit_frequency": "18 Monthly", "latest": {
            "action": "Scheduled Audit", "inspected_date": "2026-12-17", "completed_date": "2026-12-23",
            "result": "Audit - Acceptable Outcome"}}]
    assert "derived entirely or in part" in data["meta"]["attribution_statement"]
    # 24 December at 15:12 is stored as 15:12 UTC. It must not become Christmas Day.
    assert cli.day(1798125120000) == "2026-12-24" and cli.day(-2209154095000) is None and cli.day(None) is None

    for name in ("dominos", "Domino's Pizza", "DOMINOS pizza davies"):
        rows = invoke(cli.main, service(), "find", name)[1]
        assert [row["account_number"] for row in rows["results"]] == [PIZZA], name
        assert "no council audit in the past three years" in str(rows["meta"]["warnings"])
    assert invoke(cli.main, service(), "find", "bakehouse cafe")[1]["results"][0]["name"] == "Dinsdale Bakehouse And Caf\u00e9"
    # An apostrophe can stand anywhere in a word.
    for name, wanted in (("Xi'An Food Bar", "xian"), ("Xi'An Food Bar", "Xi'an Food"), ("K'aute Pasifika", "kaute"),
                         ("You Don't Graze Me NZ", "don't graze"), ("Lukey J's", "lukey js"), ("Waffle'n", "wafflen")):
        named = service()
        next(f for f in named.layers[PREMISES]["features"] if f["attributes"]["FID"] == 16152)["attributes"]["Food_Premise_Name"] = name
        assert [row["name"] for row in invoke(cli.main, named, "find", wanted)[1]["results"]] == [name], wanted
    # The service answers HTTP 404 to an address of about 2,000 characters.
    assert len(arcgis.urlencode({"where": arcgis.like("Food_Premise_Name", ["extraordinarily"] * 4 + ["restaurants" * 9] * 9)})) < 1400
    row = invoke(cli.main, service(), "find", "mcdonalds")[1]["results"][0]
    assert row["latest"] is None and "no completed inspection" in invoke(cli.main, service(), "find", "mcdonalds", json_output=False)[1]
    # The same registration listed twice is one result.
    data = invoke(cli.main, service(), "find", "four square")[1]
    assert len(data["results"]) == 1 and data["results"][0]["registration"] == "Inactive"
    assert invoke(cli.main, service(), "find", "four square", "--registration", "active")[1]["results"] == []

    code, data = invoke(cli.main, service(), "find", "Hogwarts")
    assert code == 0 and data["results"] == [] and "No registration has that trading name" in data["meta"]["warnings"][0]
    for args in (("find", "a"), ("find", "?!"), ("find", "thai", "--registration", "closed"), ("history", "1"),
                 ("history", "272.1900.99999999.001"), ("history", "x' OR '1'='1")):
        assert invoke(cli.main, service(), *args)[0] == 2, args

    data = invoke(cli.main, service(), "history", THAI)[1]
    assert [row["completed_date"] for row in data["results"]] == [
        "2026-12-23", "2025-07-14", "2024-02-19", "2022-05-04", "2020-10-19", "2020-10-08"]
    assert data["results"][4]["result"] == "* Completed" and data["results"][4]["inspected_date"] is None
    assert data["meta"]["premises"][0]["name"] == "Thai Classic"
    page = invoke(cli.main, service(), "history", THAI, "--limit", "2", "--offset", "2")[1]
    assert page["results"][0]["completed_date"] == "2024-02-19" and page["meta"]["next_offset"] == 4
    short, full = (invoke(cli.main, service(), "history", PIZZA, *more)[1] for more in ((), ("--all",)))
    assert len(full["results"]) == len(short["results"]) + 1 and "1 paperwork record(s) left out" in str(short["meta"]["warnings"])

    # An intervention by the council is no paperwork. It shows in the history, and is not taken for an audit result.
    stepped = service()
    letter = next(f["attributes"] for f in stepped.layers[ACTIONS]["features"] if f["attributes"]["Action_Code"] == "ALDG")
    letter.update(Action_Code="RAI ", Action_Description="Regist. Authority Intervention", Completed_Date=1700000000000)
    data = invoke(cli.main, stepped, "history", PIZZA)[1]
    assert data["results"][0]["action"] == "Regist. Authority Intervention" and "paperwork" not in str(data["meta"]["warnings"])
    assert set(data["results"][0]) == {"action", "inspected_date", "completed_date", "result"}
    assert invoke(cli.main, stepped, "find", "dominos")[1]["results"][0]["latest"]["result"] == "Audit - Acceptable Outcome"

    # Paperwork that carries a result of its own is never hidden.
    told = service()
    letter = next(f["attributes"] for f in told.layers[ACTIONS]["features"] if f["attributes"]["Action_Code"] == "ALDG")
    letter.update(Action_Code="RAI ", Result_Code="SUOP", Result_Description="Suspension of Operations", Completed_Date=1700000000000)
    data = invoke(cli.main, told, "find", "dominos")[1]
    assert data["results"][0]["latest"]["result"] == "Suspension of Operations"

    odd = service()
    first = odd.layers[ACTIONS]["features"]
    next(f for f in first if f["attributes"]["FID"] == 61153)["attributes"]["Completed_Date"] = 4102444800000
    code, data = invoke(cli.main, odd, "find", "thai classic")
    assert code == 0 and data["meta"]["skipped"] == 1 and data["meta"]["partial"]
    assert data["results"][0]["latest"]["completed_date"] == "2025-07-14" and "future" in data["meta"]["skipped_records"][0]["reason"]
    late = service()
    next(f for f in late.layers[ACTIONS]["features"] if f["attributes"]["FID"] == 61153)["attributes"]["Inspected_Date"] = 1798300000000
    assert "after the completed date" in str(invoke(cli.main, late, "find", "thai classic")[1]["meta"]["warnings"])

    down = service()
    down.override = lambda path, query: arcgis.nzfetch.FetchError("timed out") if "Verification" in path else None
    assert invoke(cli.main, down, "find", "thai classic")[0] == 5  # no name without its result
    hollow = service()
    hollow.layers[PREMISES]["features"] = []
    assert invoke(cli.main, hollow, "find", "thai")[0] == 6 and invoke(cli.main, hollow, "history", THAI)[0] == 6
    for args in (("find", "thai classic"), ("history", THAI)):
        check_failures(cli.main, service(), *args)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
