#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
from contextlib import redirect_stdout
import io
import json
import subprocess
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

from smoke_test import check_fixtures


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        (("--postcode", "abc", "--json"), 2),
        (("--limit", "0", "--json"), 2),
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


def check_answers():
    from unittest.mock import patch
    import cli

    fixture = Path(__file__).parents[1] / "tests/fixtures/source-sample.json"
    first, second = json.loads(fixture.read_text())["features"]
    first.update(phone="08 0000 0000", url="https://example.invalid/clinic")
    second.update(phone="N/A", url="javascript:void(0)")
    rows = [first, second, dict(first, name="Odd Clinic", lat=None), None]

    def response(url=cli.URL):
        return json.dumps({"features": rows}).encode(), "application/json", url

    with (patch.object(cli, "STATES", {"NT"}), patch.object(cli, "MIN_ROWS", 2),
          patch.object(cli.nzfetch, "fetch_bytes", return_value=response()) as fetch):
        answer = cli.run(["Exāmple, NT 0810"])
        one, two = answer["results"]
        assert one["phone"] == first["phone"] and one["website"] == first["url"]
        assert two["phone"] is None and two["website"] is None and two["practice"] is None
        info = answer["meta"]
        assert info["partial"] and info["skipped_count"] == 2 and info["listed"] == 2
        assert "Odd Clinic" in info["skipped"][0] and "#4" in info["skipped"][1]
        assert "Odd Clinic" in info["warning"]
        out = io.StringIO()
        with redirect_stdout(out):
            assert cli.main(["--postcode", "0810"]) == 0
        assert all(text in out.getvalue() for text in
                   ("Odd Clinic", first["phone"], first["url"], "Phone unknown", "Website unknown"))
        assert cli.run(["Odd Clinic"])["error"]["code"] == 6
        geo = cli.run(["Clinic", "--format", "geojson"])
        assert geo["features"][0]["properties"] == one and geo["meta"]["partial"]
        assert cli.contact({"url": "www.example.invalid"}) == (None, "www.example.invalid")
        rows[:] = [dict(first, name="Example Medical Doctors"),
                   dict(first, name="Example Medical, Dental and Skin")]
        fetch.return_value = response()
        answer = cli.run(["Medical,", "--limit", "1"])
        assert answer["meta"]["matched"] == 1 and answer["results"][0]["practice"] == rows[1]["name"]
        assert cli.run(["Medical, D"])["results"] == answer["results"]
        assert cli.run([","])["results"] == answer["results"]
        assert cli.run(["Exāmple NT 0810"])["meta"]["matched"] == 2
        assert cli.contact({"phone": "0", "url": "https://-bad.example"}) == (None, None)
        assert cli.contact({"phone": "13 12 34"}) == ("13 12 34", None)
        fetch.return_value = response(cli.URL + "?redirect")
        assert cli.run(["Clinic"])["error"]["code"] == 6
        fetch.return_value = (b"<html>Offline</html>", "text/html", cli.URL)
        assert cli.run(["Clinic"])["error"]["code"] == 6


if __name__ == "__main__":
    check_answers()
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
