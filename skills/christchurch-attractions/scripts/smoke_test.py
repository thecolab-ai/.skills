#!/usr/bin/env python3
"""Check holiday labels, ticket terms and a live attraction."""
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/tram.html").read_text()


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE):
        data = cli.lookup("tram")
    assert data["results"][-1] == {"ticket": "Family*", "listed_price": "NZ$30"}
    assert "Christmas Day" in data["meta"]["hours"][2]
    assert "2:30pm" in data["meta"]["additional_notes"][0]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture tickets and holiday note")
    try:
        data = cli.lookup("gondola")
        tram = cli.lookup("tram")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert tram["results"] and any("Christmas Day" in x for x in tram["meta"]["hours"])
        assert data["meta"]["total"] == len(data["results"]) == 4 and data["meta"]["paging_complete"]
        assert any("Last ride down" in x for x in data["meta"]["hours"])
        print("[PASS] live", data["meta"]["attraction"], len(data["results"]), "groups")
