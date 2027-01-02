#!/usr/bin/env python3
"""Offline checks of the council tree lookup."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, refused, text
from smoke_test import CCC, WCC, fixtures

URL, WCC_URL = cli.COUNCILS["christchurch"].url, cli.COUNCILS["wellington"].url


def trees(arguments, **service):
    return [r["tree_id"] for r in ask(cli, arguments, **service)[0]["results"]]


def replies(columns, *rows, points=False):
    """An address list that holds these rows."""
    data = {"fields": [{"name": c} for c in columns], "features": [{"attributes": dict(zip(columns, r))} | (
        {"geometry": {"x": 174.7 + i / 100, "y": -41.3}} if points else {}) for i, r in enumerate(rows)]}
    return patch.object(cli.gis, "call", lambda url, params: (data, url))


def check_large_park():
    def many(layers):
        rows = layers[URL]["features"]
        sample = next(f for f in rows if f["attributes"]["SiteName"] == "Whitburn Avenue")
        rows[:] = [dict(sample, attributes=dict(sample["attributes"], TreeID=i, Species=f"Tree {i}")) for i in range(1, 102)]
    result, _ = ask(cli, [*CCC, "--street", "Whitburn Avenue"], change=many)
    assert sum(group["trees"] for group in result["meta"]["by_species"]) == 101


def main() -> int:
    check_large_park()
    reader_checks()
    fixtures()
    common_checks(cli, [*CCC, "--street", "Whitburn Avenue"], URL, required="Species")
    here = [*CCC, "--lat", "-43.53", "--lon", "172.63"]

    # Removed trees and stumps are counted, and listed only on request. An observation dated 3014 is an entry error.
    near, _ = ask(cli, here)
    assert near["meta"]["removed_or_stump_hidden"] == 3 and not {90000, 50185} & {r["tree_id"] for r in near["results"]}
    assert {90000, 50185, 51703} <= set(trees([*here, "--include-removed"]))
    future = next(r for r in near["results"] if r["tree_id"] == 135333)
    assert future["last_observed"] is None and "last_observed" in future["source_errors"] and not near["meta"]["partial"]
    park, _ = ask(cli, [*CCC, "--street", "Hagley Park South"])
    assert park["results"] == [] and park["meta"]["removed_or_stump_hidden"] == 2 and park["meta"]["complete"]
    assert "(Stump)" in text(cli, [*CCC, "--street", "Hagley Park South", "--include-removed"])

    # Species: whole words first, both Wellington columns, and a whole city paged at the source.
    assert trees([*WCC, "--species", "cupressus", "--street", "Parsons Glen"]) == [41571]
    city, server = ask(cli, [*CCC, "--species", "silver fir", "--limit", "2", "--page", "2"])
    assert city["meta"]["total_matching"] == 6 and len(city["results"]) == 2 and city["meta"]["has_more"]
    assert "ServiceStatus NOT IN ('Removed','Stump')" in [a["where"] for a in server.asked if "resultOffset" in a][0]
    assert ask(cli, [*WCC, "--species", "cordyline"])[0]["meta"]["species_matched"] == ["Cordyline australis"]
    assert "scientific names only" in ask(cli, [*WCC, "--species", "pohutukawa"], 2)[0]["error"]["message"]
    with patch.object(cli, "MOST_NAMES", 0):
        assert "longer name" in ask(cli, [*CCC, "--species", "kowhai"], 2)[0]["error"]["message"]
        assert trees([*here, "--species", "kowhai"]) == [5000]

    # A real street without trees is an empty answer. An unknown one is an error that names what is close.
    with patch.object(cli, "is_street", lambda name, council: True):
        quiet, _ = ask(cli, [*WCC, "--street", "Lambton Quay"])
    assert quiet["results"] == [] and quiet["meta"]["complete"] and quiet["meta"]["other_sites_with_that_word"] == ["Lambton Que"]
    with patch.object(cli, "is_street", lambda name, council: False):
        assert "Hagley Park South" in ask(cli, [*CCC, "--street", "Hagley Park"], 2)[0]["error"]["message"]
    with replies(("full_road_name",), ("Lambton Quay",)):
        assert cli.is_street("lambton quay", "wellington") and not cli.is_street("lambton", "wellington")
    with replies(("RoadNamePrefix", "RoadName", "RoadNameSuffix"), (None, "Whitburn", "Avenue")):
        assert cli.is_street("whitburn avenue", "christchurch")

    # Wellington addresses
    names = ("full_road_name", "suburb_locality", "full_address")
    with replies(names, ("Bay Road", "Kilbirnie", "9A Bay Road, Kilbirnie"), ("Bay Road", "Kilbirnie", "9 Bay Road, Kilbirnie"), points=True):
        assert cli.wellington_address("9 Bay Rd, Kilbirnie, Wellington 6022") == (-41.3, 174.71, "9 Bay Road, Kilbirnie")
        assert cli.wellington_address("9A Bay Rd, Kilbirnie") == (-41.3, 174.7, "9A Bay Road, Kilbirnie")
        assert refused(cli.wellington_address, "9Z Bay Rd, Kilbirnie")
        assert "not in Wellington" in refused(cli.wellington_address, "9 Bay Rd, Tawa") and refused(cli.wellington_address, "Bay Road")
    with replies(names, ("Main Road", "Tawa", "5 Main Road, Tawa"), ("Main Road", "Karori", "5 Main Road, Karori"), points=True):
        assert "Add the suburb" in refused(cli.wellington_address, "5 Main Road")

    # Wellington keeps its own dates, publisher and errors.
    old, _ = ask(cli, [*WCC, "--street", "Mark Avenue"])
    assert old["results"][0]["last_observed"] == "2024-07-01" and "STALE" in old["meta"]["warnings"][0]
    assert ask(cli, ["--council=wellington", "--street", "Mark Avenue"], 5, fail=cli.gis.nzfetch.FetchError("down"))[0]["meta"]["source_url"] == WCC_URL
    for bad in ([*CCC], ["--street", "Whitburn Avenue"], ["--council", "dunedin", "--species", "oak"], [*CCC, "--street", ""], [*CCC, "--species", "ab"],
                [*CCC, "--street", "5 Whitburn Avenue"], [*WCC, "--lat", "-43.53", "--lon", "172.63"], [*CCC, "--species", "triffid"],
                [*CCC, "--lat", "-43.53", "--lon", "172.63", "--radius", "5000"]):
        ask(cli, bad, 2)
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
