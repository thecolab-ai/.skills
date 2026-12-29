#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    from pathlib import Path
    from unittest.mock import patch
    import json
    import cli

    sample = json.loads((Path(__file__).parents[1] / 'tests/fixtures/source-sample.json').read_text())
    catalogue = {"metas": {"default": {"records_count": 0}, "custom": {
        "last-updated-custom": "2026-10-22", "update-due-custom": "2027-02-25"}}}
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    replies = [catalogue, empty]
    args = []
    for flags in (["--json"], []):
        with (patch.object(cli, "fetch", side_effect=replies),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    for replies in ([catalogue, sample], [catalogue, dict(empty, error="maintenance")]):
        with (patch.object(cli, "fetch", side_effect=replies),
              redirect_stdout(StringIO())):
            assert cli.main(args + ["--json"]) == 6


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase

    url = cli.URL + "/records?limit=100&order_by=community_hall_name"
    body = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = body, "application/json", url.replace("?", "/?").replace("+", "%20")
        assert cli.fetch(url) == json.loads(body)
        get.return_value = body, "application/json", url.partition("?")[0]
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


def check_answers():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second = sample["results"]
    catalog = {"metas": {"default": {"records_count": 2}, "custom": {
        "last-updated-custom": "2026-10-22", "update-due-custom": "2026-02-25"}}}
    hall = dict(second, community_hall_name="C.J. Greenfield Hall", location="CJ Greenfield Park, Freeman Road",
                rooms_tables="Hall 2, seating capacity 160 people",
                rooms_audio_visual_equipment="Meeting room 1, seating capacity 6 people", rooms_piano="Hall 2, Yes",
                rooms_kitchen_or_kitchenette="Shared", rooms_air_conditioning="Yes", stage_access="Steps",
                path_from_on_premise_disability_park="Ramp", parking_notes="Off street", facilities_notes="No oven",
                parties_loud_noise="No", weekend_function="No", summary="Community venue")
    # A query may start or end in the middle of a word. Keep literal substrings
    # alongside the new variants for the initials in C.J. Greenfield.
    for query, expected in (("J. G", hall), ("C J Grēenfield", hall), ("CJ Greenfield", hall),
                            ("C J Greenfield Park", hall), ("a R", first), (".", hall)):
        with patch.object(cli, "fetch", side_effect=[catalog, dict(sample, results=[first, hall])]):
            code, result = smoke_test.run("--search", query)
            assert code == 0 and [r["community_hall_name"] for r in result["results"]] == [
                expected["community_hall_name"]], query
    for bad in (None, {}, dict(first, stage="unknown"), dict(first, rooms_seating_capacity="100"), hall):
        page = dict(sample, results=[hall, bad])
        with patch.object(cli, "fetch", side_effect=[catalog, page]) as fetch:
            code, result = smoke_test.run("--search", "C J Grēenfield", "--seats", "150")
            assert code == 0 and result["meta"]["skipped_count"] == 1 and result["meta"]["partial"]
            assert "row 2" in result["meta"]["skipped"][0] and len(result["results"]) == 1
            if bad:
                assert bad["community_hall_name"] in result["meta"]["warning"]
            item = result["results"][0]
            assert item["largest_room_seats"] == 160
            for key in cli.DETAILS:
                assert item[key] == hall[key] and key in fetch.call_args.args[0]
    with patch.object(cli, "fetch", side_effect=[catalog, page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "Stage access - Steps" in out.getvalue() and "Skipped 1" in out.getvalue()
    with patch.object(cli, "fetch", side_effect=[catalog, dict(sample, error="offline")]):
        assert smoke_test.run()[0] == 6
    with patch.object(cli, "fetch", side_effect=[catalog, dict(sample, results=[first, {}])]):
        assert smoke_test.run("--search", "Centenary")[0] == 6

if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty_listing()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
        result["checks"].append("hall_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
