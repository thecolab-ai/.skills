#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
from smoke_test import check_fixtures
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from provenance import (  # noqa: E402
    add_spatial_arguments,
    error_envelope,
    geojson_envelope,
    parse_bbox,
    provenance,
    result_envelope,
)

def check_provenance_contract() -> None:
    check_fixtures()

    # Synthetic metadata tests do not claim a live source or a verified licence.
    meta = provenance("https://example.invalid/data", "Fixture publisher")
    assert "licence" not in meta and "latest_data" not in meta
    cached = provenance(
        "https://example.invalid/data", "Fixture publisher",
        licence="Fixture terms", latest_data="2026-09", retrieved_at="2026-10-01T01:02:03Z",
    )
    assert cached["licence"] == "Fixture terms" and cached["latest_data"] == "2026-09"
    assert cached["retrieved_at"] == "2026-10-01T01:02:03Z"
    normalised = provenance(
        "https://example.invalid/data", "Fixture publisher",
        retrieved_at="2026-10-01T14:02:03+13:00",
    )
    assert normalised["retrieved_at"] == cached["retrieved_at"]
    try:
        provenance("https://example.invalid/data", "Fixture publisher", retrieved_at="2026-10-01T01:02:03")
    except ValueError:
        pass
    else:
        raise AssertionError("naive retrieval timestamp accepted")
    assert result_envelope([], cached)["results"] == []
    failure = error_envelope(4, "rate-limited", meta, retry_after="60")
    assert failure["error"]["type"] == "blocked" and failure["error"]["retry_after"] == "60"

    assert parse_bbox("174,-37,175,-36") == (174.0, -37.0, 175.0, -36.0)
    invalid_boxes = (
        "174,-37,175", "a,b,c,d", "nan,-37,175,-36", "174,-37,inf,-36",
        "175,-37,174,-36", "174,-36,175,-37", "-181,-37,175,-36",
        "174,-91,175,-36", "174,-37,181,-36", "174,-37,175,91", "174,-37,174,-36",
    )
    for invalid in invalid_boxes:
        try:
            parse_bbox(invalid)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"invalid bbox accepted: {invalid}")
    parser = argparse.ArgumentParser()
    add_spatial_arguments(parser)
    args = parser.parse_args(["--bbox", "174,-37,175,-36", "--format", "geojson"])
    assert args.bbox == (174.0, -37.0, 175.0, -36.0) and args.format == "geojson"
    assert parser.parse_args(["--bbox=-180,-90,180,90"]).bbox == (-180.0, -90.0, 180.0, 90.0)
    collection = geojson_envelope([], meta)
    assert collection == {"type": "FeatureCollection", "features": [], "meta": meta}


def main() -> int:
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    from pathlib import Path
    from unittest.mock import patch
    import json
    import cli

    sample = json.loads((Path(__file__).parents[1] / 'tests/fixtures/fields.json').read_text())
    replies = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    args = ["--bbox", "149.0,-35.5,149.001,-35.499"]
    for flags in (["--json"], []):
        with (patch.object(cli, "fetch", side_effect=replies),
              patch.object(cli.time, "sleep"),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    with patch.object(cli, "fetch", side_effect=[[{"count": "0", "max_updated_at": None}], []]), patch.object(cli.time, "sleep"):
        result = cli.lookup(args)
        assert "error" not in result and result["results"] == []
    for replies in ([[{"count": "0"}], sample], [[{"count": "0", "next": 2}], []], [[], []]):
        with (patch.object(cli, "fetch", side_effect=replies),
              patch.object(cli.time, "sleep"),
              redirect_stdout(StringIO())):
            assert cli.main(args + ["--json"]) == 6


def check_redirects():
    from unittest import TestCase
    from unittest.mock import patch
    import cli

    url = cli.endpoint(",".join(cli.CORE), (149, -35.5, 149.001, -35.499), True)
    path, query = url.split("?")
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("%24", "$")
    invalid = (path, url + "&page=2", path + "/other?" + query)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"[]", "application/json", canonical)
        assert cli.fetch(url) == []
        for final in invalid:
            fetch.return_value = (b"[]", "application/json", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch(url)


def check_field_answers():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    from smoke_test import offline
    import cli

    field, = offline("--field", "101")["results"]
    assert field["ownership"] == field["maintained_by"] == "SPORTS AND RECREATION FACILITIES"
    assert field["leased"] == "UNLEASDED"
    assert offline("--ground", "Ō’Connor")["results"][0]["leased"] is None
    assert {"leased", "ownership", "maintained_by"} <= set(cli.EXTRAS + cli.CORE)

    def variants(rows):
        rows[0].update(asset_sub_type="AUSTRALIAN RULES/CRICKET", location="KALEEN DISTRICT PLAYING FIELD")
        rows[1].update(asset_sub_type="CRICKET PITCH", location="HARRISON DISTRICT PLAYING FIELDS")
    match, = offline("--ground", "Kaleen–District Playing Fields", "--sport", "AFL", change=variants)["results"]
    assert match["asset_sub_type"] == "AUSTRALIAN RULES/CRICKET"
    match, = offline("--sport", "cricket pitches", "--ground", "fields", change=variants)["results"]
    assert match["asset_sub_type"] == "CRICKET PITCH"

    def mixed_names(rows):
        rows[0]["location"] = "DEAKIN DISTRICT PLAYING FIELD"
        rows[1]["location"] = "DEAKIN DISTRICT PLAYING FIELDS"
    ground = ("--ground", "Deakin District Playing Fields")
    listed, = offline(*ground, change=mixed_names)["results"]
    assert listed["asset_id"] == "FACI169"
    fallback, = offline(*ground, "--field", "101", change=mixed_names)["results"]
    assert fallback["asset_id"] == "SFLD547"
    assert len(offline("--ground", "Deakin District Playing Field", change=mixed_names)["results"]) == 2
    locked = offline("--sport", "practice nets—locked",
                     change=lambda rows: rows[1].update(asset_sub_type="PRACTICE NETS - LOCKED"))
    assert locked["results"][0]["asset_id"] == "FACI169"

    for change in (lambda r: r[1].pop("operational_state"), lambda r: r[1].update(leased=[]),
                   lambda r: r[1].update({":updated_at": None}), lambda r: r[1].update(surface_area="bad"),
                   lambda r: r[1]["the_geom"]["coordinates"][0][0].pop()):
        result = offline("--format", "geojson", change=change)
        asset, = result["features"]
        assert asset["properties"]["asset_id"] == "SFLD547" and asset["properties"]["leased"] == "UNLEASDED"
        meta = result["meta"]
        assert meta["skipped"] == 1 and meta["skipped_ids"] == ["FACI169"]
        assert meta["total"] == 2 and meta["returned"] == 1 and "FACI169" in meta["note"]
    invalid = offline("--sport", "nets", change=lambda r: r[1].pop("operational_state"))
    assert invalid["error"]["code"] == 6 and "FACI169" in invalid["error"]["message"]
    assert offline(change=lambda r: r.__setitem__(1, None))["meta"]["skipped_ids"] == ["row 2"]

    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/fields.json").read_text())
    summary = dict(count="3", max_updated_at=rows[0][":updated_at"])
    with (patch.object(cli, "fetch", side_effect=[[summary], [*rows, rows[1]]]),
          patch.object(cli.time, "sleep"), redirect_stdout(StringIO()) as out):
        assert cli.main([]) == 0
    assert all(t in out.getvalue() for t in ("Skipped 2", "FACI169", "ownership", "maintained by", "UNLEASDED"))
    with (patch.object(cli, "fetch", side_effect=[[dict(summary, count="2", max_updated_at="2025-01-01T00:00:00Z")], rows]),
          patch.object(cli.time, "sleep")):
        assert cli.lookup([])["error"]["code"] == 6
    # A missing timestamp must not suppress a mismatch with the portal's maximum.
    rows[1].pop(":updated_at")
    newer = dict(count="2", max_updated_at="2026-10-10T00:00:00Z")
    with patch.object(cli, "fetch", side_effect=[[newer], rows]), patch.object(cli.time, "sleep"):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_field_answers()
    check_redirects()
    check_empty_listing()
    raise SystemExit(main())
