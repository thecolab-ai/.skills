#!/usr/bin/env python3
"""Offline tests on recorded council fields, then the repository contract."""
from datetime import datetime
from pathlib import Path
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("layer.json")
KEY = next(iter(LAYERS))
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)


def service():
    return Service(LAYERS)


def check():
    code, data = invoke(cli.main, service(), "fields", "--name", "onerahi FOOTBALL")
    assert code == 0 and data["meta"]["matched"] == 3 and not data["meta"]["partial"]
    first = data["results"][0]
    assert first == {"ground": "Onerahi Airport Sportsfield B", "field": "Onerahi Airport B Football 1",
                     "field_state": "Closed - Maintenance", "code": "Maintain",
                     "last_updated": "2026-12-18T11:15:03+13:00"}
    assert data["results"][1]["last_updated"].endswith("+12:00")  # an edit in winter time
    assert "12 days ago" in data["meta"]["warnings"][0]

    closed = invoke(cli.main, service(), "fields", "--state", "closed")[1]["results"]
    assert closed and {row["code"] for row in closed} == {"Closed", "Maintain"}
    assert len(invoke(cli.main, service(), "fields", "--state", "maintenance")[1]["results"]) < len(closed)
    # The staff phone number inside one published state never comes out.
    waipu = invoke(cli.main, service(), "fields", "--state", "non-council")[1]["results"]
    assert [row["field_state"] for row in waipu] == ["Non-Council managed"]
    assert "021" not in str(waipu)
    # A field without a ground name is still found by its own name.
    assert invoke(cli.main, service(), "fields", "--name", "Okara 1")[1]["results"][0]["ground"] is None

    # No match, and no closures, are answers. An unknown state is not.
    code, data = invoke(cli.main, service(), "fields", "--name", "Eden Park")
    assert code == 0 and data["results"] == [] and "No listed field" in data["meta"]["warnings"][-1]
    code, data = invoke(cli.main, service(), "fields", "--state", "weather")
    assert code == 0 and data["results"] == []
    assert invoke(cli.main, service(), "fields", "--state", "shut")[0] == 2
    assert invoke(cli.main, service(), "fields", "--name", "...")[0] == 2
    assert invoke(cli.main, service(), "fields", "--nam", "x")[0] == 2

    grounds = invoke(cli.main, service(), "grounds")[1]["results"]
    assert sum(row["fields"] for row in grounds) == len(LAYERS[KEY]["features"])

    # One odd record is named and left out. The rest still answer.
    odd = service()
    odd.layers[KEY]["features"][0]["attributes"]["Field_Status"] = None
    code, data = invoke(cli.main, odd, "fields", "--name", "Onerahi football")
    assert code == 0 and len(data["results"]) == 3
    assert data["meta"]["partial"] and data["meta"]["skipped"] == 1 and data["meta"]["skipped_records"][0]["name"]
    for feature in odd.layers[KEY]["features"]:
        feature["attributes"]["Field_Status"] = None
    assert invoke(cli.main, odd, "fields")[0] == 6

    # A new state is shown as published, with a note.
    new = service()
    new.layers[KEY]["features"][-1]["attributes"]["Field_Status"] = "Flooded until 12 July"
    code, data = invoke(cli.main, new, "fields")
    assert code == 0 and "Flooded until 12 July" in str(data["results"]) and "New state" in str(data["meta"]["warnings"])

    # Pages are followed, a page cut short is partial, and an empty list is not an answer.
    paged = service()
    paged.cap = 5
    assert invoke(cli.main, paged, "fields")[1]["meta"]["matched"] == len(LAYERS[KEY]["features"])
    cut = service()
    cut.cap = 5
    cut.override = lambda path, query: {"features": [], "exceededTransferLimit": True} if query.get("resultOffset") == "5" else None
    code, data = invoke(cli.main, cut, "fields")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["returned"] == 5
    none = service()
    none.layers[KEY]["features"] = []
    assert invoke(cli.main, none, "fields")[0] == 6

    code, shown = invoke(cli.main, service(), "fields", "--name", "Hora Hora", json_output=False)
    assert code == 0 and "Closed - Maintenance" in shown and "Data date: 2026-12-18" in shown and cli.LICENCE in shown
    check_failures(cli.main, service(), "fields")


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
