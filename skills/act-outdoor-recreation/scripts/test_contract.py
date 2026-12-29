#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
from contextlib import redirect_stderr, redirect_stdout
import io
from unittest.mock import patch
import argparse
import json
from smoke_test import check_fixtures, offline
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


def check_asset_search():
    assert offline("fitness", "--match", "“FĪSI–237”")["results"][0]["asset_id"] == "FISI237"
    chin = offline("fitness", "--match", "chin–up",
                   change=lambda rows: rows[0].update(asset_sub_type="CHINUP BAR"))
    assert [r["asset_id"] for r in chin["results"]] == ["FISI143"]
    assert len(offline("skate", "--match", "minor")["results"]) == 2
    for value in ("asphalt", "“Wīndeyer–Street”"):
        found = offline("courts", "--match", value, "--suburb", "Wātson")
        assert [r["asset_id"] for r in found["results"]] == ["BSKT58", "BSKT59"]
    assert not offline("courts", "--match", "asphalt", "--suburb", "Cook")["results"]
    assert len(offline("courts", "--match", "halfcourt")["results"]) == 1

    def add_owner(rows):
        rows[0].update(ownership="Parks", maintained_by="North Operations")

    geo = offline("courts", "--format", "geojson", change=add_owner)
    first, second = [f["properties"] for f in geo["features"]]
    assert first["ownership"] == "Parks" and first["maintained_by"] == "North Operations"
    assert second["ownership"] is None and second["maintained_by"] is None
    blank = offline("fitness", "--match", "rings", "--suburb", "Bēlconnen",
                    change=lambda rows: rows[1].update(ownership="", maintained_by=" \u00a0"))
    assert not blank["meta"]["partial"]
    rings, = blank["results"]
    assert rings["asset_id"] == "FISI237"
    assert rings["ownership"] is None and rings["maintained_by"] is None
    partial = offline("fitness", change=lambda rows: rows[0].pop("asset_id"))
    assert partial["meta"]["skipped"][0]["name"].endswith("PARALLEL BARS")
    assert partial["meta"]["skipped_count"] == 1 and len(partial["results"]) == 2

    import cli
    with patch.object(cli, "lookup", return_value=offline("courts", change=add_owner)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["courts"]) == 0
    assert "owner Parks | maintained by North Operations" in out.getvalue()
    failure = offline("fitness", "--match", "FISI143", change=lambda rows: rows[0].pop("asset_id"))
    with patch.object(cli, "lookup", return_value=failure), redirect_stderr(io.StringIO()) as err:
        assert cli.main(["fitness", "--match", "FISI143"]) == 6
    assert "Skipped 1" in err.getvalue() and "PARALLEL BARS" in err.getvalue()


def main() -> int:
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        check_asset_search()
        from unittest.mock import patch
        import cli
        replies = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
        with patch.object(cli, "fetch", side_effect=replies), patch.object(cli.time, "sleep"):
            empty = cli.lookup(["fitness"])
        assert empty["results"] == [] and "listed" in empty["meta"]["note"]
        for flags in (["--json"], []):
            with patch.object(cli, "fetch", side_effect=replies), patch.object(cli.time, "sleep"), \
                    redirect_stdout(io.StringIO()) as out:
                assert cli.main(["fitness", "--bbox", "149.0,-35.5,149.001,-35.499"] + flags) == 0, out.getvalue()
            assert "No assets listed" in out.getvalue(), out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        for bad in ([{"count": "0", "next": 2}], [], [{"count": "1"}]):
            with patch.object(cli, "fetch", side_effect=[bad, []]), patch.object(cli.time, "sleep"):
                assert cli.lookup(["fitness"])["error"]["code"] == 6
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_redirects():
    from unittest import TestCase
    import cli

    url = cli.endpoint("fitness", "*,:updated_at", (149, -35.5, 149.001, -35.499), True)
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


if __name__ == "__main__":
    check_redirects()
    raise SystemExit(main())
