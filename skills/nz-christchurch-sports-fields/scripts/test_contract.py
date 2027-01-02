#!/usr/bin/env python3
"""Offline checks of the sports field and court search."""
from pathlib import Path

import cli
from contract_test import run_contract_test
from fixture_server import ask, common_checks, reader_checks, text
from smoke_test import fixtures

FIELD, COURT = (cli.LAYERS[k].url for k in ("field", "court"))


def ids(arguments, **service):
    return {(r["kind"], r["record_id"]) for r in ask(cli, arguments, **service)[0]["results"]}


def check_court_error():
    down, _ = ask(cli, ["--kind", "court"], 5, fail=cli.gis.nzfetch.FetchError("down"))
    assert down["meta"]["source_url"] == COURT


def check_hidden():
    hidden, _ = ask(cli, ["--park", "hagley"])
    assert "out of service" in hidden["meta"]["no_match"].lower()


def main() -> int:
    check_court_error()
    check_hidden()
    reader_checks()
    fixtures()
    common_checks(cli, ["--kind", "field"], FIELD, required="SportCode")
    common_checks(cli, ["--kind", "court"], COURT, required="SportCode", spatial=False)

    # One search covers both layers, and says which records came from where and how new each is.
    golf, _ = ask(cli, ["--sport", "disc golf"])
    assert {r["kind"] for r in golf["results"]} == {"field", "court"} and golf["meta"]["by_sport"] == {"Disc Golf": 3}
    assert [layer["kind"] for layer in golf["meta"]["layers"]] == ["field", "court"] and all(layer["latest_data"] for layer in golf["meta"]["layers"])
    assert "Golf" in ask(cli, ["--sport", "golf"])[0]["meta"]["sports_matched"]
    assert ids(["--sport", "golf"]) == {("court", 1396)}  # an exact name wins over Disc Golf

    # Out of service is hidden but counted, and records with no park are named.
    warren, _ = ask(cli, ["--park", "Burnside Park"])
    assert ("court", 611) not in {(r["kind"], r["record_id"]) for r in warren["results"]} and warren["meta"]["out_of_service_hidden"] == 2
    assert warren["meta"]["left_out_no_park"] == ["court 1331"] and "name no park" in warren["meta"]["notes"][-1] and not warren["meta"]["partial"]
    assert ("court", 611) in ids(["--park", "burnside", "--include-out-of-service"])
    assert ids(["--park", "opouira knights stream"]) and ids(["--surface", "asphalt"]) == ids(["--surface", "ashphalt"])

    closed, _ = ask(cli, ["--park", "hagley"])
    assert closed["results"] == [] and closed["meta"]["complete"] and closed["meta"]["out_of_service_hidden"] == 1 and closed["meta"]["no_match"]

    # One layer failing is an error, never half an answer.
    def broken(layers):
        for feature in layers[COURT]["features"]:
            feature["attributes"].pop("SportCode")
    ask(cli, ["--park", "Warren Park"], 6, change=broken)

    for bad, words in ((["--sport", "quidditch"], "Published values"), (["--sport", ""], ""), (["--park", "Narnia"], ""), (["--surface", "lava"], "Grass"),
                       (["--kind", "pool"], ""), (["--sport", "netball", "--kind", "field"], "Published values")):
        assert words in ask(cli, bad, 2)[0]["error"]["message"]
    assert "not today's ground status" in text(cli, ["--sport", "bmx"])
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
