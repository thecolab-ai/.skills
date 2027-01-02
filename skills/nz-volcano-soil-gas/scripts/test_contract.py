#!/usr/bin/env python3
"""Offline checks of survey lookup, readings, blanks and failures."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402
from source import nzfetch  # noqa: E402

OUTER = "Tongariro-EastWestTransectOuter_2026-01-07"
WHALE = "MoutohoraWhaleIsland_2025-01-29"
EARLY = "Ngauruhoe_2003-03-05"
FILES = {f"{cli.RAW}{OUTER}.csv": saved("tongariro.csv"), f"{cli.RAW}{WHALE}.csv": saved("moutohora.csv"),
         f"{cli.RAW}{EARLY}.csv": saved("ngauruhoe.csv")}


def names(data):
    return [r["survey"] for r in data["results"]]


def check():
    every = ask({}, "surveys")
    assert every["meta"]["total"] == 55 and every["meta"]["latest_data"] == "2026-01-07"
    # The list is a saved copy, so it carries the time it was read and says newer surveys may exist.
    assert every["meta"]["retrieved_at"].startswith("2026-12-30") and "Newer surveys may exist" in every["meta"]["notes"][0]
    assert all(re.search(r"/soil-gas/[\w-]+\.csv$", r["source_url"]) for r in every["results"])
    recent = ask({}, "surveys", "--place", "tongariro", "--from", "2024-02-01")
    assert names(recent) == [OUTER, "Tongariro-RedCrater_2024-04-24"]
    whale = ask({}, "surveys", "--place", "Moutohorā")["results"][-1]
    assert (whale["volcano"], whale["start_date"], whale["end_date"]) == ("Moutohora Whale Island", "2011-03-31", "2011-04-29")
    none = ask({}, "surveys", "--place", "raoul", "--from", "2020-01-01")
    assert none["results"] == [] and "No survey in this list" in str(none["meta"]["notes"])
    assert "Tongariro" in ask({}, "surveys", "--place", "whakaari", code=2)["error"]["message"]

    # Everyday names carry words that GeoNet leaves out of its file names.
    for name, count in (("Raoul Island", 2), ("Mt Ruapehu", 3), ("Craters of the Moon", 2), ("Lake Rotomahana", 4)):
        assert ask({}, "surveys", "--place", name)["meta"]["total"] == count, name
    assert "Taupo Motuoapa" in ask({}, "surveys", "--place", "White Island", code=2)["error"]["message"]

    outer = ask(FILES, "survey", OUTER)
    assert outer["results"][0]["co2_g_m2_day"] == 0.0  # measured, no gas found
    assert "h2s_g_m2_day" not in outer["results"][0] and outer["meta"]["measured_in_this_survey"] == ["CO2"]
    top = ask(FILES, "survey", OUTER, "--highest", "co2", "--limit", "1")
    assert (top["results"][0]["measurement"], top["results"][0]["co2_g_m2_day"]) == ("165", 30.49)
    assert top["meta"]["truncated"] and top["meta"]["latest_data"] == "2026-01-07"
    island = ask(FILES, "survey", "whale 2025")
    assert island["results"][0]["h2s_g_m2_day"] is None  # blank, so not measured
    assert island["meta"]["readings"]["h2s_g_m2_day"] == 2 and island["meta"]["measurements_in_survey"] == 4
    assert len(ask(FILES, "survey", WHALE, "--highest", "h2s")["results"]) == 2
    assert "H2S not measured" in ask(FILES, "survey", WHALE, text=True)
    hard = ask(FILES, "survey", EARLY)["results"][-1]
    assert hard["ground_temperature_c"] is None and "too hard" in hard["remarks"][0]
    hot = {f"{cli.RAW}{EARLY}.csv": saved("ngauruhoe.csv").replace(",4.3", ",2839")}
    assert "looks like an error" in ask(hot, "survey", EARLY)["results"][0]["remarks"][0]

    for bad in (("survey", "tongariro"), ("survey", "nowhere"), ("survey", OUTER, "--highest", "h2s"),
                ("survey", OUTER, "--highest", "so2"), ("surveys", "--from", "2025-02-01", "--to", "2025-01-01"),
                ("survey", "Tongariro-RedCrater_2026-13-45")):
        ask(FILES, *bad, code=2)
    # A name newer than the list is fetched as given. A 404 then means there is no such survey.
    newer = f"{cli.RAW}Tongariro-RedCrater_2026-12-20.csv"
    assert ask({newer: saved("tongariro.csv")}, "survey", "Tongariro-RedCrater_2026-12-20")["results"]
    gone = nzfetch.UnexpectedReply("HTTP 404")
    gone.status = 404
    ask({newer: gone}, "survey", "Tongariro-RedCrater_2026-12-20", code=2)
    ask({f"{cli.RAW}{OUTER}.csv": gone}, "survey", OUTER, code=6)

    odd = saved("tongariro.csv") + "300,12,5666017,1\n301,1831022\n"
    part = ask({f"{cli.RAW}{OUTER}.csv": odd}, "survey", OUTER)
    assert part["meta"]["partial"] and part["meta"]["skipped_count"] == 2 and len(part["results"]) == 5
    network_errors({f"{cli.RAW}{OUTER}.csv": saved("tongariro.csv")}, "survey", OUTER)


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
