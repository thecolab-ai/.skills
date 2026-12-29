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
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_answers():
    from unittest.mock import patch
    import cli

    page = (Path(__file__).parents[1] / "tests/fixtures/fees.html").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "text/html", cli.URL)):
        new = cli.lookup(["class-1", "--match", "new"])["results"]
        assert len(new) == 3 and all("Apply" in r["transaction"] for r in new)
        for category, query, total in (("class-2", "restoration 3 years", "$1,486, or $1,198"),
                                       ("corporation", "5–year renewal", "$2,454, or $2,427"),
                                       ("class-1", "renēwal 1 year", "$571, or $553"),
                                       ("certificate", "stock only renewal 3 years", "$236, or $230")):
            row, = cli.lookup([category, "--match", query])["results"]
            assert row["fees"]["Total fee"].startswith(total)
        assert cli.lookup(["class-1", "--match", "new 2 years"])["error"]["code"] == 2
    for marker in (b'hidden', b'style="display: none"'):
        hidden = page.replace(b"$391", b"<span " + marker + b">$391</span>", 1)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(hidden, "text/html", cli.URL)):
            data = cli.lookup(["class-1", "--match", "new 1 year"])
            assert data["meta"]["skipped_count"] == 1 and data["error"]["code"] == 6
    paged = page.replace(b"</main>", b"<a rel = 'next' href='?page=2'>Next</a></main>")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(paged, "text/html", cli.URL)):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "text/html", cli.URL + "/other")):
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_answers()
    import cli
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
