#!/usr/bin/env python3
"""Offline checks of alert level periods, New Zealand dates, names and failures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402
from source import nzfetch  # noqa: E402

ALERT = cli.VAL_URL
AVIATION = cli.RAW + "aviation-colour-codes/ACC_WhakaariWhiteIsland.csv"
FILES = {ALERT: saved("alert.csv"), AVIATION: saved("aviation.csv")}


def check():
    day = ask(FILES, "on", "whakaari", "2026-10-21")
    assert [r.get("level", r.get("colour")) for r in day["results"]] == [2, 3, "Yellow", "Orange"]
    assert day["results"][1]["period_start_nz"] == "2026-10-21T12:45+13:00"
    assert day["results"][2]["source_url"] == AVIATION and not day["meta"]["partial"]
    assert day["meta"]["latest_data"] == "2026-11-02T02:00:00Z"
    eruption = ask(FILES, "on", "White Island", "2019-12-09", "--series", "alert")
    assert [r["level"] for r in eruption["results"]] == [2, 4, 3]
    assert eruption["results"][0]["time_may_be_placeholder"] and not eruption["results"][1]["time_may_be_placeholder"]

    now = ask(FILES, "on", "whakaari", "2026-12-30", "--series", "alert")
    assert now["results"][0]["period_end_nz"] is None and "geonet-nz" in str(now["meta"]["notes"])
    before = ask(FILES, "on", "whakaari", "1990-01-01")
    assert before["results"] == [] and "starts on 1995-08-01" in str(before["meta"]["notes"])
    hour = ask(FILES, "on", "whakaari", "2024-12-16", "--series", "aviation")
    assert "no aviation colour code between 2024-12-16T10:09" in str(hour["meta"]["notes"])
    twice = ask(FILES, "on", "whakaari", "2013-05-01", "--series", "aviation")
    assert len(twice["results"]) == 1  # GeoNet lists this period two times
    some = ask(FILES, "history", "whakaari", "--from", "2026-10-22", "--to", "2026-11-01", "--series", "alert")
    assert [r["level"] for r in some["results"]] == [3]
    text = ask(FILES, "on", "whakaari", "2026-10-21", text=True)
    assert "alert level 3: Minor volcanic eruption" in text and "Also from:" in text

    # Every name reaches its own pair of files.
    for name, files in (("Mt Taranaki", ("Taranaki", "TaranakiMaunga")), ("Tūhua", ("MayorIsland", "TuhuaMayorIsland")),
                        ("Auckland", ("AucklandVolcanicField", "AucklandVolcanicFeild")), ("Taupō", ("Taupo",) * 2)):
        assert cli.VOLCANOES[cli.find(name)][:2] == files
    assert len(ask({}, "volcanoes")["results"]) == 12
    for bad in (("on", "erebus", "2020-01-01"), ("on", "ruapehu", "2027-01-05"), ("on", "ruapehu", "yesterday"),
                ("history", "ruapehu", "--from", "2020-02-01", "--to", "2020-01-01"), ("on", "", "2020-01-01"),
                ("history", "ruapehu", "--series", "ash")):
        assert ask({}, *bad, code=2)["error"]["message"]

    one = ask({**FILES, AVIATION: nzfetch.FetchError("timed out")}, "on", "whakaari", "2026-10-21")
    assert one["meta"]["partial"] and one["meta"]["unavailable"] == ["aviation colour code"] and len(one["results"]) == 2
    odd = FILES[ALERT] + "2026-12-01T00:00:00Z,2026-12-02T00:00:00Z,9,3,Unknown,x,y\nbroken\n"
    part = ask({ALERT: odd}, "history", "whakaari", "--series", "alert")
    assert part["meta"]["skipped_count"] == 2 and part["meta"]["partial"] and part["results"]
    ask({ALERT: FILES[ALERT].replace("VAL System Version", "Version")}, "history", "whakaari", "--series", "alert", code=6)
    network_errors({ALERT: FILES[ALERT]}, "history", "whakaari", "--series", "alert")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
