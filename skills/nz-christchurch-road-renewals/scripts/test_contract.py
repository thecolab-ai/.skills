#!/usr/bin/env python3
"""Offline checks of the road renewal lookup."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

URL = cli.LAYER.url


def roads(arguments, **service):
    return [r["road"] for r in ask(cli, arguments, **service)[0]["results"]]


def address_list(*names):
    """The council's address list, holding these roads as (prefix, name, suffix)."""
    columns = ("RoadNamePrefix", "RoadName", "RoadNameSuffix")
    reply = {"fields": [{"name": c} for c in columns], "features": [{"attributes": dict(zip(columns, n))} for n in names]}
    return patch.object(cli.gis, "call", lambda url, params: (reply, url))


def rename(old, new):
    def change(layers):
        for feature in layers[URL]["features"]:
            if feature["attributes"]["road_id"] == old:
                feature["attributes"]["road_id"] = new
    return change


def main() -> int:
    reader_checks()
    ask(cli, ["--road", "Fictitious Road", "--asset", "footpath"], 2)
    fixtures()
    common_checks(cli, ["--asset", "road"], URL, required="planning_status")

    # Names are written many ways. A road that only appears in another road's label is not a match.
    assert cli.words_of("BEACH ROAD1 ACCESS") == ["beach", "road", "1", "access"] and cli.words_of("Saint Asaph St") == ["st", "asaph", "street"]
    assert cli.words_of("MT PLEASANT RD") == cli.words_of("Mount Pleasant Road") and cli.words_of("ARCON DRV 1")[:2] == ["arcon", "drive"]
    assert set(roads(["--road", "dyers pass road"])) == {"DYERS PASS RD 1"} and len(roads(["--road", "Cashmere"])) == 4
    with address_list((None, "Hendersons", "Road"), ("Old", "Tai Tapu", "Road")):
        assert cli.is_road(cli.words_of("Hendersons Rd")) and cli.is_road(["old", "tai", "tapu"]) and not cli.is_road(["tai", "tapu"])
    with patch.object(cli, "is_road", lambda words: True):
        other, _ = ask(cli, ["--road", "Hendersons Road"])
    assert other["results"] == [] and other["meta"]["other_roads_with_that_word"] and "does not mean" in other["meta"]["no_match"]
    assert "Check the spelling" in ask(cli, ["--road", "Hendersons Road"], 2)[0]["error"]["message"]
    _, server = ask(cli, ["--road", "Dyers Pass Rd", "--year", "2026/27", "--asset", "footpath"])
    assert "UPPER(road_id) LIKE '%D%Y_R%S%' AND financial_year IN ('2026/27') AND asset_type = 'Pathway'" in {a.get("where") for a in server.asked}

    # The programme numbers the halves of a street that the address list calls North and South.
    halves, _ = ask(cli, ["--road", "Carrington Street South"], change=rename("CARRINGTON ST", "CARRINGTON ST 2 BEALEY TO GLOUCESTER"))
    assert halves["results"][0]["road"].startswith("CARRINGTON ST 2") and "without the last word" in halves["meta"]["notes"][-1]

    # Four identical records in the source are one section.
    merged, _ = ask(cli, ["--road", "Buchanans Road"])
    assert len(merged["results"]) == 1 and merged["meta"]["identical_records_merged"] == 3 and not merged["meta"]["partial"]

    assert "2026/27" in ask(cli, ["--year", "2050/51"], 2)[0]["error"]["message"]
    assert "Ready To Deliver" in ask(cli, ["--planning-status", "maybe"], 2)[0]["error"]["message"]
    for bad in ([], ["--road", ""], ["--road", "12 Augusta Street"], ["--road", "Augusta Street, Sumner"], ["--asset", "bridge"],
                ["--year", "2026"], ["--year", ""]):
        ask(cli, bad, 2)
    assert "AUGUSTA ST, Pathway, metres 10 to 431: 2026/27, Ready To Deliver" in text(cli, ["--road", "Augusta Street"])
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
