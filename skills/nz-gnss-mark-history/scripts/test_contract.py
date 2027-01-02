#!/usr/bin/env python3
"""Offline checks of mark records, dates, joins and failures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402
from source import nzfetch  # noqa: E402

FILES = {cli.MARKS: saved("marks.csv"), **{url: saved(f"{part}.csv") for part, url in cli.FILES.items()}}


def codes(data):
    return [r["mark"] for r in data["results"]]


def check():
    day = ask(FILES, "mark", "auck", "--date", "2015-06-01")
    r = day["results"][0]
    assert (r["mark"], r["name"], r["network_name"]) == ("AUCK", "Whangaparaoa No 3", "The LINZ national CGPS network")
    assert [a["model"] for a in r["antennas"]] == ["TRM57971.00"] and r["antennas"][0]["height_above_mark_m"] == 0.055
    assert [x["model"] for x in r["receivers"]] == ["TRIMBLE NETR9"]
    assert r["positions"][0]["datum"] == "NZGD2000" and r["monuments"][0]["monument_type"] == "Pillar"
    assert day["meta"]["date_utc"] == "2015-06-01" and not day["meta"]["partial"]
    swap = ask(FILES, "mark", "AUCK", "--date", "2019-10-23")["results"][0]
    assert [a["model"] for a in swap["antennas"]] == ["TRM57971.00", "TRM115000.00"]  # changed that day
    after = ask(FILES, "mark", "AUCK", "--date", "2019-10-24")["results"][0]
    assert [a["to_utc"] for a in after["antennas"]] == [None]

    moved = ask(FILES, "mark", "JTGT")["results"][0]["positions"]
    assert [(p["datum"], p["to_utc"]) for p in moved] == [("WGS84", "2026-08-09T23:59:59Z"), ("NZGD2000", None)]
    early = ask(FILES, "mark", "JTGT", "--date", "2001-01-01")
    assert early["results"][0]["positions"] == [] and early["results"][0]["antennas"] == []
    assert "not listed as a mark on 2001-01-01" in str(early["meta"]["notes"])
    text = ask(FILES, "mark", "AUCK", "--date", "2015-06-01", text=True)
    assert "antenna Trimble Navigation Ltd. TRM57971.00" in text and "installation record" in text

    assert "WGTN (Wellington Airport)" in ask(FILES, "mark", "wellington", code=2)["error"]["message"]
    assert codes(ask(FILES, "marks")) == ["AUCK", "JTGT", "WGTN"]  # one row a mark, with the newest position
    assert ask(FILES, "marks", "--name", "jackson")["results"][0]["datum"] == "NZGD2000"
    assert codes(ask(FILES, "marks", "--near", "174.78,-41.29", "--radius", "10")) == ["WGTN"]
    assert codes(ask(FILES, "marks", "--network", "gt")) == ["JTGT"]
    none = ask(FILES, "marks", "--name", "Nowhere")
    assert none["results"] == [] and none["meta"]["marks_in_source"] == 3
    assert '"FeatureCollection"' in ask(FILES, "marks", "--bbox", "174,-42,175,-41", "--format", "geojson", text=True)
    assert ask(FILES, "marks", "--limit", "1")["meta"]["truncated"]
    for bad in (("mark", "ZZZZ"), ("mark", "AUCK", "--date", "2027-02-01"), ("marks", "--network", "ZZ"),
                ("marks", "--radius", "5"), ("marks", "--near", "north")):
        ask(FILES, *bad, code=2)

    # One lost file leaves its part unknown (null), not empty.
    lost = ask({**FILES, cli.FILES["antennas"]: nzfetch.FetchError("timed out")}, "mark", "AUCK")
    assert lost["results"][0]["antennas"] is None and lost["results"][0]["receivers"]
    assert lost["meta"]["partial"] and lost["meta"]["unavailable"] == ["antennas"]
    # An unreadable record for this mark is unknown (null), never "No antennas are recorded".
    antennas = cli.FILES["antennas"]
    bent = ask({**FILES, antennas: FILES[antennas].replace(",WGTN,", ",WGTN,x")}, "mark", "WGTN")
    assert bent["results"][0]["antennas"] is None and bent["meta"]["unavailable"] == ["antennas"], bent
    assert "No antennas are recorded" not in str(bent["meta"]["notes"]) and "(WGTN)" in bent["meta"]["skipped"][0]
    assert ask(FILES, "marks", "--near=-176.5,-43.9")["results"] == []
    odd = {**FILES, cli.MARKS: FILES[cli.MARKS].replace("-41.323456999", "-141.3")}
    assert "marks line" in ask(odd, "marks")["meta"]["skipped"][0] and ask(odd, "marks")["meta"]["partial"]
    ask(odd, "mark", "WGTN", code=6)
    ask({**FILES, cli.MARKS: FILES[cli.MARKS].replace("Datum", "System")}, "marks", code=6)
    network_errors({cli.MARKS: FILES[cli.MARKS]}, "marks")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
