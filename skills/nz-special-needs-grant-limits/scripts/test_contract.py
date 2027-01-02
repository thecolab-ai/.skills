#!/usr/bin/env python3
"""Offline checks: merged categories, wording kept, dates, filters and failures."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
import schedules
from offline import ask, failures, kit, run
from smoke_test import PAGES, fixture, rows

from contract_test import audit_skill

EMERGENCY = cli.FOLDER + cli.TABLES["emergency"][0]


def tables():
    result, = ask(cli, PAGES, "get", "emergency")["results"]
    assert result["effective_from"] == "2023-10-01" and result["page_modified"] == "2026-10-19"
    assert any("exceeded only in exceptional circumstances" in c for c in result["conditions"])
    assert [g["heading"].split("in a ")[1] for g in result["groups"]] == ["26-week period", "52-week period", "104 week period"]
    licence = [r for r in rows(result) if r["category"] == "Driver Licence"]
    assert len(licence) == 17 and licence[7]["detail"] == "New > Learner Licence > Class 1" and licence[7]["amounts"][0]["nzd"] == 96.1
    assert licence[-1]["detail"] == "Reinstatement of driver licence" and licence[-1]["status"] == "recoverable"
    overseas, = [r for r in rows(result) if "Overseas" in r["category"]]
    assert overseas["amounts"][0]["published"] == "Cost of reasonable expenses" and overseas["amounts"][0]["nzd"] is None
    assets, = ask(cli, PAGES, "get", "asset-limits")["results"]
    assert "for food must have no cash assets" in " ".join(assets["conditions"])
    assert [r["amounts"][0]["nzd"] for r in rows(assets)] == [1411.22, 2351.46]
    income, = ask(cli, PAGES, "get", "income-limits")["results"]
    assert "transitioning from care" in income["groups"][1]["heading"] and "at 1 April 2026" in income["groups"][1]["notes"][0]
    assert income["groups"][0]["rows"][1]["amounts"][0] == {"measure": "Gross weekly income limit", "published": "$1,010.41",
                                                            "nzd": 1010.41, "period": "per week"}
    disaster, = ask(cli, PAGES, "get", "civil-defence")["results"]
    parent = [r for r in disaster["groups"][0]["rows"] if r["category"] == "Sole parent"][0]["amounts"]
    assert [a["published"] for a in parent] == ["$261.00 plus $130.50 for each dependent child", "$37.29 plus $18.64 for each dependent child"]
    assert [(a["nzd"], a["period"]) for a in parent] == [(None, "per week"), (None, "per day")]
    waiting, = ask(cli, PAGES, "get", "stand-down")["results"]
    assert all(a["nzd"] is None and a["period"] is None for r in rows(waiting) for a in r["amounts"])
    grants, = ask(cli, PAGES, "get", "re-establishment")["results"]
    refugee = rows(grants)[0]["amounts"][0]
    assert refugee["nzd"] is None and "$5,000 in total" in refugee["published"]


def filters():
    travel = ask(cli, PAGES, "get", "all", "--match", "travel")
    assert [r["table"] for r in travel["results"]] == ["emergency"] and len(rows(travel["results"][0])) == 6
    assert "cash asset rule" in ask(cli, PAGES, "get", "emergency", "--match", "food")["meta"]["warnings"][-1]
    assert len(rows(ask(cli, PAGES, "get", "emergency", "--match", "52")["results"][0])) == 34
    two = ask(cli, PAGES, "get", "civil-defence", "--match", "not billeted sole")["results"][0]
    assert [r["amounts"][0]["nzd"] for r in rows(two)] == [521.52]
    none = ask(cli, PAGES, "get", "emergency", "--match", "wheelchair", code=2)
    assert "Emergency medical equipment" in none["error"]["message"]
    for argv in (["get", "food"], ["get"], ["get", "emergency", "--on", "2030-01-01"], ["get", "benefit-transfer", "--on", "2020-01-01"],
                 ["get", "emergency", "--match", " "], ["history", "all"]):
        ask(cli, PAGES, *argv, code=2)
    assert len(ask(cli, {}, "tables")["results"]) == 8


def older():
    past = ask(cli, PAGES, "get", "emergency", "--on", "2023-09-30", "--match", "bedding")
    assert past["results"][0]["effective_from"] == "2022-12-05" and past["results"][0]["title"].startswith("At 5 December 2022")
    everything = ask(cli, PAGES, "get", "all")
    assert len(everything["results"]) == 8 and not everything["meta"]["partial"]
    assert {r["table"]: r["effective_from"] for r in everything["results"]}["benefit-transfer"] is None


def broken():
    for text in ("$1,2,34", "$ 1 200", "$58.34 - 60.50"):
        assert schedules.amount(text) is None
    unread = []
    table = [["Category", "Limit"], ["First", "$1"], ["Second"], ["Third", ""], ["Last", "$3"]]
    kept = schedules.read_rows(table, "", "", unread)
    assert [r["category"] for r in kept] == ["First", "Last"] and len(unread) == 2
    for invalid in ("At 31 February 2022", "At December 2022"):
        bad = {**PAGES, EMERGENCY: PAGES[EMERGENCY].replace("At 5 December 2022", invalid)}
        assert ask(cli, bad, "get", "emergency")["results"][0]["effective_from"] == "2023-10-01"
        ask(cli, bad, "get", "emergency", "--on", "2023-09-30", code=6)
    assert ask(cli, PAGES, "get", "all", "--on", "2026-09-27")["meta"]["partial"]
    part = ask(cli, {**PAGES, EMERGENCY: kit.nzfetch.FetchError("timed out")}, "get", "all")
    assert part["meta"]["partial"] and part["meta"]["failed"][0]["table"] == "emergency" and len(part["results"]) == 7
    first = PAGES[EMERGENCY].index("<tr>")
    odd = PAGES[EMERGENCY][:first] + "<tr><td>loose</td></tr>" + PAGES[EMERGENCY][first:]
    kept = ask(cli, {**PAGES, EMERGENCY: odd}, "get", "emergency")
    assert kept["meta"]["partial"] and "26-week" in kept["meta"]["warnings"][1] and len(kept["results"][0]["groups"]) == 2
    ask(cli, {**PAGES, EMERGENCY: odd}, "get", "emergency", "--match", "food", code=6)  # it may be in the unread part
    ask(cli, {**PAGES, EMERGENCY: PAGES[EMERGENCY].replace("1 October 2023", "last year")}, "get", "emergency", code=6)
    failures(cli, "get", "emergency")
    failures(cli, "history", "rural")
    code, out, _ = run(cli, PAGES, "get", "emergency", "--match", "dental")
    assert code == 0 and "$1000 per immediate family member" in out and "Applies from: 2023-10-01" in out


def visible_table():
    import mapguide
    html = ('<html><meta name="DC.Date.modified" content="2026-02-30"><div id="content"><h1>T</h1>'
            '<table><tr hidden><td>old</td></tr><tr><td>new</td><td hidden>old</td></tr></table></div></html>')
    page = mapguide.parse(html, mapguide.ROOT)
    assert page["page_modified"] is None and page["sections"][0]["tables"] == [[["new"]]]


if __name__ == "__main__":
    visible_table()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    with patch.object(schedules, "today", lambda: date(2026, 12, 30)):
        tables()
        filters()
        older()
        broken()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
