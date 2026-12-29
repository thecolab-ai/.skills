#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
from unittest.mock import patch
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


def check_lookup():
    import cli
    fixtures = Path(__file__).parents[1] / "tests/fixtures"
    licences = (fixtures / "licences.html").read_bytes()
    registration = (fixtures / "registration.html").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (licences, "", cli.PAGES["licences"])
        rows = cli.lookup(["licences", "--match", "adding a trade"])["results"]
        assert [r["fees"] for r in rows] == [["195"], ["208"]]
        assert rows[1]["warning"]
        assert len(cli.lookup(["licences", "--match", "new application"])["results"]) == 3
        damaged = licences.replace(b">382<", b"><", 1)
        fetch.return_value = (damaged, "", cli.PAGES["licences"])
        report = cli.lookup(["licences"])["meta"]
        assert report["skipped_count"] == 1 and "Building contractor licence" in report["skipped"][0]
        replacement = b"<h2>Replacement</h2><table><tr><th>Licence type</th><th>Fee ($)</th></tr>" \
                      b"<tr><td>Contractor licence</td><td>61</td></tr>" \
                      b"<tr><td>processing component</td><td>61</td></tr>" \
                      b"<tr><td>fixed component</td><td>-</td></tr></table>"
        fetch.return_value = (licences.replace(b"</main>", replacement + b"</main>"), "", cli.PAGES["licences"])
        assert cli.lookup(["licences", "--match", "replacement"])["results"][0]["fees"] == ["61"]
        fetch.return_value = (registration, "", cli.PAGES["registration"])
        rows = cli.lookup(["registration", "--match", "civil–engineering"])["results"]
        assert [r["category"] for r in rows] == ["New registration", "Vary a registration", "Renewal", "Restoration"]
        assert all(r["classes"] == ["Design practitioner – civil engineering"] for r in rows)
        rows = cli.lookup(["registration", "--match", "renewal"])["results"]
        assert len(rows) == 3 and all(r["category"] == "Renewal" for r in rows)
        rows = cli.lookup(["registration", "--match", "vārying your registration"])["results"]
        assert [r["fees"] for r in rows] == [["$187"]]
        # Older tables have no appendix of individual practitioner classes.
        original = registration.split(b"<h3>List of building practitioner classes")[0] + b"</main></html>"
        fetch.return_value = (original, "", cli.PAGES["registration"])
        data = cli.lookup(["registration", "--match", "professional engineer"])
        assert len(data["results"]) == 4 and data["meta"]["partial"]
        assert data["meta"]["total"] == 8 and data["meta"]["class_warning"]
        assert cli.lookup(["registration", "--match", "civil engineering"])["error"]["code"] == 6
        for broken in (registration.replace(b">Restoration</th>", b">Renewal</th>"),
                       registration.replace(b"</main>", b'<a REL = "next" href="/more">More</a></main>')):
            fetch.return_value = (broken, "", cli.PAGES["registration"])
            assert cli.lookup(["registration"])["error"]["code"] == 6
        fetch.return_value = (registration, "", cli.PAGES["registration"] + "/")
        assert cli.lookup(["registration"])["error"]["code"] == 6
        fetch.return_value = (registration.replace(b"other classes<ul>", b"unknown<ul>"), "", cli.PAGES["registration"])
        assert cli.lookup(["registration"])["error"]["code"] == 6


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        check_lookup()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    import cli
    page = (Path(__file__).parents[1] / "tests/fixtures/licences.html").read_text()
    assert "Stale" in cli.parse(page, "licences", datetime(2027, 7, 1).date())[1]["conditions"]
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
