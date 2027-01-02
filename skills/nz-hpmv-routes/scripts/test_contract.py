#!/usr/bin/env python3
"""Offline checks of the HPMV lookups against trimmed real replies."""
from pathlib import Path

import checks
import cli
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]


def roads() -> None:
    layers = load("local-road")
    names = {f["attributes"]["fullRoadName"] for layer in layers.values() for f in layer["features"]}
    assert "AVALON DRIVE" in names
    # The source filter is imitated: only records whose name stands in the question's name list come back.
    def keep(values: dict, where: str) -> bool:
        return " IN (" not in where or f"'{values['fullRoadName']}'" in where

    source = Source(layers, keep)
    code, data = ask(cli.main, ["road", "Avalon Dr", "--council", "hamilton", "--json"], source)
    assert code == 0 and [r["road"] for r in data["results"]] == ["AVALON DRIVE"], data
    row = data["results"][0]
    assert row["mou_status"] == "MOU Agreed" and row["extent"].startswith("from Ellicott Road") and row["map_box"]
    asked = source.asked[-1]["where"]
    assert "fullRoadName IN ('AVALON DRIVE')" in asked and "roadControllingAuthority = 'Hamilton City Council'" in asked
    code, data = ask(cli.main, ["road", "Nowhere Rd", "--json"], Source(layers, lambda v, w: "1=0" not in w))
    assert code == 0 and data["results"] == [] and "not shown to be closed" in " ".join(data["meta"]["notes"])
    # A limit in the comments must reach the reader.
    code, text = ask(cli.main, ["road", "--bbox", "172.6,-43.7,172.8,-43.5"], Source(layers))
    assert code == 0 and "COMMENT: for vehicles carrying dangerous goods only" in text
    code, data = ask(cli.main, ["road", "--council", "Atlantis", "--json"], Source(layers))
    assert code == 2 and "Hamilton City Council" in data["error"]["message"]
    # A road that is still being discussed is not passed off as agreed.
    next(iter(layers.values()))["features"][0]["attributes"]["MOUStatus"] = "MOU In Discussion"
    code, data = ask(cli.main, ["road", "--council", "hamilton", "--json"], Source(layers))
    assert any("MOU In Discussion" in n for n in data["meta"]["notes"])


def highways() -> None:
    for given, codes in (("5", ["005"]), ("SH1N", ["01N"]), ("1", ["01N", "01S"]), ("State Highway 29a", ["29A"]), ("sh 005", ["005"])):
        assert cli.highway_prefixes(given) == codes, given
    layers = load("state-highway")
    for bad in ("0", "M1", "5%", "5' OR 1=1"):
        assert ask(cli.main, ["highway", bad, "--json"], Source(layers))[0] == 2, bad
    source = Source(layers)
    code, data = ask(cli.main, ["highway", "5", "--near", "-37.98,175.77", "--radius-m", "2000", "--json"], source)
    assert code == 0 and data["meta"]["highway_codes"] == ["005"]
    asked = source.asked[-1]
    assert "fullRoadName LIKE '005-%'" in asked["where"] and asked["distance"] == 2000 and asked["geometry"] == "175.77,-37.98"


def questions() -> None:
    for argv in (["road"], ["highway"], ["road", ""], ["road", "%%"], ["road", "--radius-m", "5", "--council", "x"],
                 ["road", "--near", "175.2,-37.7"], ["road", "--bbox", "1,2,3"]):
        code, data = ask(cli.main, [*argv, "--json"], Source(load("local-road", "state-highway")))
        assert code == 2 and data["results"] == [], (argv, data)


if __name__ == "__main__":
    checks.everywhere()
    checks.standard(cli.main, ["road", "--near", "-37.77,175.24"], ["local-road"])
    checks.standard(cli.main, ["highway", "5"], ["state-highway"])
    roads()
    highways()
    questions()
    raise SystemExit(contract_test.run_contract_test(SKILL))
