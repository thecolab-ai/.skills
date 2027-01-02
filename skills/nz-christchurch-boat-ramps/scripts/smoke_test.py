#!/usr/bin/env python3
"""Saved ramps first, then two bounded live questions."""
import cli
from fixture_server import ask, smoke


def fixtures():
    data, _ = ask(cli, ["--name", "lyttelton"])
    rows = {r["ramp_id"]: r for r in data["results"]}
    assert set(rows) == {86261, 86263, 311225}
    main = rows[86261]
    assert (main["site"], main["material"], main["length_m"], main["width_m"], main["ownership"]) == ("Lyttelton Port", "Concrete", 50.41, 12.1, "CCC")
    assert main["surveyed"] == "2023-06-05" and rows[86263]["owner_type"] == "Lessee"


def everything(data):
    assert data["meta"]["total_matching"] > 40 and not data["meta"]["partial"], data["meta"]["warnings"]
    assert {"Concrete", "Wood"} <= {r["material"] for r in data["results"]} and all(r["site"] for r in data["results"])


def akaroa(data):
    rows = data["results"]
    assert len(rows) >= 3 and all(r["distance_m"] <= 6001 for r in rows) and any("Akaroa" in (r["description"] or "") for r in rows)


if __name__ == "__main__":
    raise SystemExit(smoke(cli, fixtures, (("all ramps", ["--limit", "200"], everything),
                                           ("near Akaroa", ["--lat", "-43.804", "--lon", "172.967", "--radius", "6000"], akaroa))))
