#!/usr/bin/env python3
"""Saved road sections first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    street = ask(cli, ["--road", "Carrington Street"])[0]["results"]
    assert len(street) == 1 and (street[0]["start_m"], street[0]["end_m"], street[0]["financial_year"]) == (5, 266, "2029/30")
    assert (street[0]["planning_status"], street[0]["treatment"], street[0]["proposed_material"]) == ("Shortlist", "Full street reconstruction", "Chip Seal")
    path = ask(cli, ["--road", "augusta st", "--asset", "footpath"])[0]["meta"]
    assert path["latest_data"].startswith("2026-12-24T") and "financial year" in path["notes"][0]


def street(data):
    assert data["results"] and all(r["road"].startswith("COLOMBO ST") for r in data["results"])


def year(data):
    assert data["meta"]["total_matching"] > 50 and {r["financial_year"] for r in data["results"]} == {data["meta"]["year_matched"][0]}


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("Colombo Street", ["--road", "Colombo Street"], street),
                                           ("footpaths in one year", ["--year", "2027/28", "--asset", "footpath"], year))))
