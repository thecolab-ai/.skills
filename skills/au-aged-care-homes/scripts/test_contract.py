#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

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

import cli
from smoke_test import check_fixtures, fixture


def check_home_filters():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def invoke(data, *args, human=False):
        response = (data, "", cli.URL)
        with patch.object(cli, "PROGRAMS", {"Residential Care": 2}), patch.object(cli, "STATES", {"NT": 2}), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=response), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            if human:
                assert cli.main(list(args)) == 0
                return out.getvalue(), err.getvalue()
            return cli.run(list(args))

    raw = fixture(rows)
    home, = invoke(raw, "--provider", "Rēgis–Aged", "--lga", "“Darwin”", "--state", "nt")["results"]
    assert (home["home"], home["lga"], home["organisation_type"]) == (
        "Regis Tiwi", "Darwin", "Private Incorporated Body")
    assert len(invoke(raw, "--lga", "darwin")["results"]) == 2
    assert invoke(raw, "--provider", "regional")["results"][0]["home"] == "Juninga Centre"
    for args in (["--lga", "dar"], ["--provider", "regional", "--name", "Regis"],
                 ["--lga", " ’ "], ["--provider", " ", "--postcode", "0810"]):
        assert invoke(raw, *args)["error"]["code"] == 2

    for change in (dict(Y=""), dict(F=""), dict(B=""), dict(G="810"), dict(W="")):
        bad = fixture(rows[:-1] + [dict(rows[-1], **change)])
        result = invoke(bad, "--postcode", "0810")
        meta = result["meta"]
        assert result["results"] == [home] and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"] == [{"source_row": 6, "home": "Juninga Centre"}]
        assert meta["total_residential"] == 2 and meta["matched"] == 1
        miss = invoke(bad, "--name", "Juninga")
        assert miss["error"]["code"] == 6 and miss["meta"]["skipped"] == meta["skipped"]
    bad = fixture(rows, duplicate_beds=True)
    out, err = invoke(bad, "--postcode", "0810", human=True)
    assert "Community Based" in out and "LGA (2023): Darwin" in out
    assert "Skipped 1" in err and "AUS row 5 Regis Tiwi" in err
    changed = fixture([rows[0], dict(rows[1], V="Region"), *rows[2:]])
    assert invoke(changed, "--suburb", "Tiwi")["error"]["code"] == 6


def check_earlier_columns():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    earlier = [{k: v for k, v in row.items() if k not in ("V", "W")} for row in rows]
    with patch.object(cli, "PROGRAMS", {"Residential Care": 2}), patch.object(cli, "STATES", {"NT": 2}), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(fixture(earlier), "", cli.URL)):
        data = cli.run(["--postcode", "0810"])
        assert [r["operational_beds"] for r in data["results"]] == [135, 26]
        assert all(r["lga"] is None and r["organisation_type"] is None for r in data["results"])
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 0
        assert cli.run(["--lga", "Darwin"])["error"]["code"] == 6
        assert cli.run(["--name", "nowhere"])["error"]["code"] == 2
        assert cli.run(["--postcode", "0810", "--page", "2"])["error"]["code"] == 2


def check_changed_categories():
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    for change in (dict(B="New program"), dict(F="XYZ")):
        raw = fixture(rows[:-1] + [dict(rows[-1], **change)])
        with patch.object(cli, "PROGRAMS", {"Residential Care": 2}), patch.object(cli, "STATES", {"NT": 2}), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", cli.URL)):
            data = cli.run(["--postcode", "0810"])
            assert not data["results"] and data["error"]["code"] == 6


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        (("--name", " ", "--json"), 2),
        (("--postcode", "810", "--json"), 2),
        (("--thecolab-invalid-option", "--json"), 2),
    )
    for arguments, expected_code in cases:
        completed = subprocess.run(
            [sys.executable, str(cli), *arguments],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert completed.returncode == expected_code, completed.stderr
        assert not completed.stderr, completed.stderr
        payload = json.loads(completed.stdout)
        meta = payload["meta"]
        assert meta["source_url"] and meta["publisher"]
        assert meta["retrieved_at"].endswith("Z")
        retrieved = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00"))
        assert retrieved.utcoffset() == timedelta(0)
        assert isinstance(payload["results"], list)
        if expected_code:
            assert payload["results"] == []
            assert payload["error"]["code"] == expected_code
            assert payload["error"]["type"] == "invalid_input"
        else:
            assert "error" not in payload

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
        check_fixtures()
        check_home_filters()
        check_earlier_columns()
        check_changed_categories()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
