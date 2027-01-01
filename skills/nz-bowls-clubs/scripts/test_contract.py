#!/usr/bin/env python3
"""Offline repository and Bowls NZ directory contracts."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import json
import sys
from pathlib import Path

import cli
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_cards(sample):
    # A short last page without a forward link.
    page = sample[:sample.index("<a href=\"?")] + sample[sample.index("</div>", sample.index("<link")):]
    page = page.replace("Test &amp; Example", "Pt. Example").replace("1 Sample Road", "1 Mt Test Rd")
    card = page[page.index("<div data-centre-id"):page.index("<div role")]
    mapped = card.replace('class="centrecard"', 'data-lat="-37" data-lng="175.1" class="centrecard"')
    other = card.replace("test-club", "other").replace("Pt. Example", "Other")
    box = ["--bbox", "175,-37,176,-36"]
    with patch.object(cli, "fetch_reply", return_value=page.replace(card, mapped + other)):
        code, data = run("--name", "Point–Example", "--address", "Mount Test Road")
        assert code == 0 and data["results"][0]["name"] == "Pt. Example Club"
        row, = data["results"]
        assert (row["latitude"], row["longitude"]) == (-37, 175.1)
        code, data = run(*box)
        assert code == 0 and data["results"] == [row] and "Other Club" in data["meta"]["skipped"][0]
        assert run("--bbox", "175,-36,176,-35", "--name", "Pt")[0] == 2
        assert run("--bbox", "175,-36,176,nan")[0] == 2
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--format", "geojson"]) == 0
        geo = json.loads(out.getvalue())
        assert geo["type"] == "FeatureCollection" and geo["meta"]["matches"] == 2
        assert geo["features"][0]["geometry"] == {"type": "Point", "coordinates": [175.1, -37]}
        assert geo["features"][1]["geometry"] is None
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--format=geojson", "--bbox", "3,2,1,0"]) == 2
        assert json.loads(out.getvalue())["error"]["code"] == 2
    for bad in (mapped.replace("data-lat", "old-data-lat"),
                mapped.replace('data-lng=', 'data-lng="" data-lng='),
                mapped.replace('175.1', '17_5.1')):
        with patch.object(cli, "fetch_reply", return_value=page.replace(card, bad)):
            code, data = run()
            point, = data["results"]
            assert code == 0 and point["latitude"] is point["longitude"] is None, point
            assert run(*box)[0] == 6
    with patch.object(cli, "fetch_reply", return_value=page.replace(card, mapped + other + other)):
        code, data = run()
        assert code == 0 and data["results"] == [row] and data["meta"]["skipped_count"] == 2
        assert data["meta"]["skipped"] == ["page 1 duplicate (Other Club)"] * 2
    for bad in (other.replace("address", "unknown"), other.replace("data-centre-id", "id"),
                other.replace("/our-clubs/", "/other/"), other.replace("Ōtara", "\ufffd"),
                other.replace("href=", "data-href=")):
        with patch.object(cli, "fetch_reply", return_value=page.replace(card, bad + mapped)):
            code, data = run()
            assert code == 0 and data["results"] == [row]
            assert data["meta"]["skipped_count"] == 1 and data["meta"]["listed"] == 2
            assert data["meta"]["skipped"] == ["page 1 card 1 (Other Club)"]
            assert run("--name", "Other")[0] == 6
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([]) == 0
            assert "Skipped 1" in out.getvalue() and "-37.0, 175.1" in out.getvalue()


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/clubs.html").read_text()
    check_cards(page)
    fixtures()
    without = page[:page.index("<div data-centre-id")] + page[page.index("<div role"):]
    shell = without[:without.index("<a href")] + without[without.index("</div>"):]
    beyond = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty-page.html").read_text()
    # The live sixth page has a previous link. A first page cannot have one.
    empty = beyond[:beyond.index("<a href")] + beyond[beyond.index("</a>") + 4:]
    try:
        cli.parse(beyond, 6)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing continuation page")
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "fetch_reply", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No clubs listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for final, code in ((cli.URL + "/", 0), (cli.BASE + "/", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)):
            assert run()[0] == code
    for bad in (without, shell, beyond, empty.replace("<div role", "Unavailable<div role"),
                empty.replace("</html>", "Under maintenance</html>"), page.replace("data-centre-id", "id")):
        with patch.object(cli, "fetch_reply", return_value=bad):
            assert run()[0] == 6
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
