#!/usr/bin/env python3
"""Offline checks of the renewals lookup against trimmed real replies."""
from pathlib import Path

import checks
import cli
from checks import Source, ask, load

import contract_test

SKILL = Path(__file__).resolve().parents[1]


def works() -> None:
    source = Source(load("sections"))
    code, data = ask(cli.main, ["--highway", "SH35", "--network", "tairawhiti", "--year", "2028/29", "--treatment", "rehab", "--json"], source)
    where = [q["where"] for q in source.asked if q.get("resultOffset") == 0][0]
    assert where == ("SH IN ('35') AND networkName = 'TAIRAWHITI' AND financialYear = '28/29' AND "
                     "treatmentCategory = 'Pavement Rehabilitation'"), where
    first = data["results"][0]
    assert code == 0 and first["highway"] == "35" and first["financial_year"] == "2028/29" and first["reference_station"] == "321"
    assert (first["from_m"], first["to_m"], first["lane"], first["total_lane_length_m"]) == (930, 1417, "All", 974)
    assert first["loaded"] == "2026-12-01", "the load time is shown as a New Zealand date"
    assert len({r["section_id"] for r in data["results"]}) == 1 and len(data["results"]) == 4, "a repeated section id is not a duplicate"
    assert data["meta"]["years_in_programme"] == ["2027/28", "2028/29"]

    assert cli.highways("1") == ["1N", "1S"] and cli.highways("sh 29a") == ["29A"] and cli.highways("01B") == ["1B"]
    assert {cli.short_year(y) for y in ("2027/28", "27/28", "2027-28", "2027/2028", "2027\u201328")} == {"27/28"}
    for argv in (["--highway", "35", "--year", "2027/2"], ["--highway", "35", "--year", "2029"], ["--highway", "999"], ["--highway", "x"], ["--highway", "35", "--year", "2020/21"], ["--network", "Atlantis"],
                 ["--highway", "35", "--treatment", "gravel"], ["--year", "2027/28"], [], ["--highway", "35", "--radius-m", "50"]):
        assert ask(cli.main, [*argv, "--json"], Source(load("sections")))[0] == 2, argv

    code, data = ask(cli.main, ["--highway", "46", "--json"], Source(load("sections"), lambda values, where: "'46'" not in where))
    assert code == 0 and data["results"] == [] and any("SH46 is not in the programme at all" in n for n in data["meta"]["notes"])

    layers = load("sections")
    values = layers[cli.WORKS.url]["features"][0]["attributes"]
    values.update(RS=None, SH="E", financialYear="29/30")  # one live record has no reference station
    code, data = ask(cli.main, ["--near", "-38.68,178.07", "--json"], Source(layers))
    odd = data["results"][0]
    assert code == 0 and odd["reference_station"] is None and odd["financial_year"] == "2029/30" and data["meta"]["partial"] is False


if __name__ == "__main__":
    checks.everywhere()
    checks.standard(cli.main, ["--near", "-38.677,178.05"], ["sections"])
    works()
    raise SystemExit(contract_test.run_contract_test(SKILL))
