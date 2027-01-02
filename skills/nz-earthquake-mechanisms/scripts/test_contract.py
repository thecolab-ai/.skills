#!/usr/bin/env python3
"""Offline checks of moment tensor lookups, dates, areas and failures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402

TEXT = saved("solutions.csv")
FILES = {cli.URL: TEXT}


def ids(data):
    return [r["public_id"] for r in data["results"]]


def check():
    kaikoura = ask(FILES, "event", "2016P858000")
    r = kaikoura["results"][0]
    assert (r["time_utc"], r["time_nz"]) == ("2016-11-13T11:02Z", "2016-11-14T00:02+13:00")
    assert r["nodal_planes"][0] == {"plane": 1, "strike_deg": 219, "dip_deg": 38, "rake_deg": 128}
    assert r["centroid_depth_km"] == 16 and r["seismic_moment_dyne_cm"] == 7.04e27
    # The source writes -1 where an outside agency gave no value. That is not a measurement.
    assert r["external_agency_solution"] and r["stations_used"] is None and r["variance_reduction_percent"] is None
    assert kaikoura["meta"]["latest_data"] == "2026-12-11T19:14Z" and not kaikoura["meta"]["partial"]
    assert "plane 2: strike 354" in ask(FILES, "event", "2016p858000", text=True)
    assert ask(FILES, "event", "3366146")["results"][0]["time_nz"] == "2010-09-04T04:35+12:00"

    none = ask(FILES, "event", "2026p000001")
    assert none["results"] == [] and "No solution is listed" in none["meta"]["notes"][0]
    for bad in ("9999999", "kaikoura", "2016-858000"):
        ask(FILES, "event", bad, code=2)

    # Dates are New Zealand dates: 13 November UTC is 14 November here.
    assert ids(ask(FILES, "search", "--from", "2016-11-14", "--to", "2016-11-14")) == ["2016p858000"]
    assert ids(ask(FILES, "search", "--from", "2016-11-13", "--to", "2016-11-13")) == []
    near = ask(FILES, "search", "--near", "172.64,-43.53", "--radius", "20")
    assert ids(near) == ["3468635", "3468622"] and near["results"][0]["distance_km"] == 6.7
    assert ids(ask(FILES, "search", "--sort", "magnitude", "--limit", "2")) == ["2016p858000", "3366146"]
    assert ask(FILES, "search", "--limit", "2")["meta"]["truncated"]
    assert ids(ask(FILES, "search", "--min-mw", "7.5")) == ["2016p858000"]
    unknown = ask(FILES, "search", "--from", "2011-07-09", "--to", "2011-07-11")["results"][0]
    assert unknown["public_id"] is None and unknown["event_page"] is None
    late = ask(FILES, "search", "--from", "2026-12-20")
    assert late["results"] == [] and "newest solution" in str(late["meta"]["notes"])

    shapes = ask(FILES, "search", "--bbox", "173,-43,174,-42", "--format", "geojson", text=True)
    assert '"FeatureCollection"' in shapes and '"public_id": "2016p858000"' in shapes and "-42.6925" in shapes
    for bad in (("--bbox", "1,2,3"), ("--near", "-43.5,172.6"), ("--radius", "5"), ("--min-mw", "x"),
                ("--from", "2027-01-20"), ("--from", "2020-02-02", "--to", "2020-01-01"), ("--sort", "depth")):
        ask(FILES, "search", *bad, code=2)

    good = TEXT.splitlines()
    odd = "\n".join([*good, good[1].replace(",213,", ",413,"), good[1].replace("20030821121200", "2003"), "x,y"]) + "\n"
    part = ask({cli.URL: odd}, "event", "2016p858000")
    assert part["meta"]["partial"] and part["meta"]["skipped_count"] == 3 and len(part["results"]) == 1
    # A solution that is there but unreadable is an error, not "No solution is listed".
    broken = {cli.URL: TEXT.replace("2016p858000,20161113110200", "2016p858000,2016")}
    assert "could not be read" in ask(broken, "event", "2016p858000", code=6)["error"]["message"]
    assert ask(broken, "event", "3366146")["meta"]["partial"]
    assert ids(ask(FILES, "search", "--near=-178,-30")) == []
    ask({cli.URL: good[0] + "\n"}, "search", code=6)
    ask({cli.URL: TEXT.replace("strike1", "strikeA")}, "search", code=6)
    network_errors(FILES, "event", "2016p858000")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
