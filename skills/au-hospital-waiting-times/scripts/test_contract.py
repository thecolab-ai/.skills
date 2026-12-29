#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli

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

from smoke_test import check_fixtures, fixture


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        (("search", " ", "--json"), 2),
        (("emergency", "..", "--year", "2026", "--json"), 2),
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
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_redirects():

    body = json.dumps(fixture("empty-extract")).encode()
    args = ["surgery", "H0371", "--year", "1901"]

    def reordered(url, **opts):
        path, query = url.split("?")
        return body, "", path + "/?" + "&".join(reversed(query.split("&")))

    conflicting = body.replace(b'"total_results_available":', b'"total_results_available": 10, "total_results_available":')
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (conflicting, "", url)):
        assert cli.run(args)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reordered):
        assert cli.run(args)["meta"]["source_count"] == 0
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "", url.replace("H0371", "H0372"))):
        assert cli.run(args)["error"]["code"] == 6
    directory = json.dumps(fixture("empty-directory")).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(directory, "", cli.DIRECTORY.split("?")[0])):
        assert cli.run(["search", "Melbourne"])["error"]["code"] == 6


def check_conflicts():
    with patch.object(cli, "fetch") as fetch:
        data = fixture("hosp")
        units = data["result"]
        units.extend([dict(units[0], reporting_unit_name="Other campus"),
                      dict(units[0], reporting_unit_code="H0372", reporting_unit_name="Royal Park")])
        fetch.return_value = data
        doc = cli.run(["search", "Royal"])
        assert [r["code"] for r in doc["results"]] == ["H0372"]
        assert doc["meta"]["skipped_count"] == 2
        assert cli.run(["search", "H0371"])["error"]["code"] == 6
        data = fixture("es26")
        extract = data["result"]
        extract["data"].append(dict(extract["data"][0], formatted_value="1 day"))
        extract["pagination"].update(results_returned=3, total_results_available=3)
        fetch.return_value = data
        args = ["surgery", "H0371", "--year", "2026"]
        doc = cli.run(args)
        assert [r["suppression"] for r in doc["results"]] == ["NP"]
        assert doc["meta"]["skipped_count"] == 2
        assert cli.run(args + ["--filter", "knee"])["error"]["code"] == 6
        extract["pagination"].update(starting_result_index=3)
        assert cli.run(args)["error"]["code"] == 6


def check_answers():
    from contextlib import redirect_stdout
    from io import StringIO

    with patch.object(cli, "fetch") as fetch:
        data = fixture("hosp")
        data["result"].append({"reporting_unit_name": "Incomplete clinic"})
        fetch.return_value = data
        result = cli.run(["search", "“Rōyal–Melbourne City”"])
        assert result["results"][0]["code"] == "H0371"
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"] == [dict(position=2, name="Incomplete clinic")]
        assert cli.run(["search", "missing"])["error"]["code"] == 6
        data["result"][0]["reporting_unit_name"] = "St Vincent's Hospital [Darlinghurst]"
        assert cli.run(["search", "St. Vincent’s Darlinghurst"])["meta"]["matches"] == 1
        assert cli.run(["search", "‘H0371’"])["meta"]["matches"] == 1
        args = ["surgery", "H0371", "--year", "2026"]
        data = fixture("es26")
        fetch.return_value = data
        knee, other = data["result"]["data"]
        knee.update(peer_group_name="Major hospitals", formatted_peer_value="218 days")
        other.update(peer_group_name="Major hospitals", formatted_peer_value="NP")
        result = cli.run(args)
        first, second = result["results"]
        assert first["peer_group"] == "Major hospitals" and first["peer_value"] == "218 days"
        assert second["peer_value"] is None and second["value"] is None
        assert cli.run(args + ["--filter", "’—"])["error"]["code"] == 2
        knee["formatted_value"] = "30%"
        result = cli.run(args)
        assert result["results"] == [second] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"] == [dict(position=1, name="Total knee replacement")]
        with redirect_stdout(StringIO()) as out:
            assert cli.main(args) == 0
        assert "Skipped 1 • Total knee replacement" in out.getvalue()
        assert "Peer group • Major hospitals" in out.getvalue()
        assert cli.run(args + ["--filter", "knee"])["error"]["code"] == 6
        other["formatted_value"] = ""
        assert cli.run(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_conflicts()
    check_answers()
    check_redirects()
    data = fixture("hosp")
    data["version_information"]["date_uploaded"] = "2020-01-01"
    with patch.object(cli, "fetch", return_value=data):
        result = cli.run(["search", "Mélbourne"])
        assert result["results"][0]["code"] == "H0371" and "400 days" in result["meta"]["scope"]
    for name, args in [("empty-directory", ["search", "Melbourne"]),
                       ("empty-extract", ["surgery", "H0371", "--year", "1901"])]:
        data = fixture(name)
        with patch.object(cli, "fetch", return_value=data):
            empty = cli.run(args)
            assert empty["results"] == [] and "No entries listed" in empty["meta"]["scope"]
            if name == "empty-extract":
                assert "latest_data" not in empty["meta"]
                assert empty["meta"]["requested_period_end"] == "1901-06-30"
            data["error"] = "unavailable"
            assert cli.run(args)["error"]["code"] == 6
            del data["error"]
            if name == "empty-extract":
                data["result"]["pagination"]["total_results_available"] = 1
                assert cli.run(args)["error"]["code"] == 6
                data["result"]["pagination"]["total_results_available"] = False
                assert cli.run(args)["error"]["code"] == 6
    raise SystemExit(main())
