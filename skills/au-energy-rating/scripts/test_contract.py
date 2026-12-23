#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import contextlib
import http.client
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

def check_json_case(stdout: str, stderr: str, expected_code: int) -> None:
    assert not stderr, stderr
    payload = json.loads(stdout)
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
        assert payload["results"]


def check_provenance_contract() -> None:
    import cli as skill_cli

    package = json.loads(
        (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "package-show.json").read_text(
            encoding="utf-8"
        )
    )

    def fetch(url: str) -> dict:
        assert url.startswith("https://data.gov.au/data/api/3/action/package_show?")
        return package

    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = skill_cli.main(["package", "--json"], fetch=fetch)
    assert code == 0
    check_json_case(stdout.getvalue(), stderr.getvalue(), 0)

    cli = Path(__file__).with_name("cli.py")
    completed = subprocess.run(
        [sys.executable, str(cli), "--thecolab-invalid-option", "--json"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert completed.returncode == 2, completed.stderr
    check_json_case(completed.stdout, completed.stderr, 2)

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

    # HTTP 401/403 must classify as blocked (exit 4), HTTP 404 as upstream_unavailable (exit 5),
    # never schema_failure (exit 6).
    for status, expected_code in ((401, 4), (403, 4), (404, 5), (503, 5)):
        try:
            skill_cli.decode_response(status, {}, b"error")
        except skill_cli.SkillError as exc:
            assert exc.code == expected_code, f"HTTP {status}: expected exit {expected_code}, got {exc.code}"
        else:
            raise AssertionError(f"HTTP {status} was not rejected")

    # Non-standard NaN/Infinity JSON constants must fail closed as schema_failure (exit 6).
    try:
        skill_cli.decode_response(200, {}, b'{"success": true, "value": NaN}')
    except skill_cli.SkillError as exc:
        assert exc.code == 6
    else:
        raise AssertionError("NaN JSON constant accepted")

    # Stream / socket errors must classify as upstream_unavailable (exit 5), never raw traceback.
    for exc_obj in (http.client.IncompleteRead(b"partial"), ConnectionResetError("reset")):
        class _FailOpener:
            def open(self, req, timeout=None, e=exc_obj):
                raise e

        with patch("urllib.request.build_opener", return_value=_FailOpener()):
            try:
                skill_cli.fetch_json(skill_cli.PACKAGE_URL)
            except skill_cli.SkillError as err:
                assert err.code == 5, f"{type(exc_obj).__name__}: expected exit 5, got {err.code}"
            else:
                raise AssertionError(f"{type(exc_obj).__name__} was not rejected")


def check_previews():
    from urllib.parse import parse_qs, urlparse
    from smoke_test import ACTIVE_ID, load, run_main

    package = load("package-show.json")
    data = load("datastore-preview.json")
    result = data["result"]
    first, = result["records"]

    def invoke(response, *args, expected=0):
        calls = []

        def fetch(url):
            calls.append(url)
            if "package_show" in url:
                return package
            parts = parse_qs(urlparse(url).query)
            if parts["limit"] == ["0"]:
                return {"success": True, "result": dict(result, records=[], limit=0)}
            return {"success": True, "result": response}

        code, stdout, stderr = run_main(["preview", ACTIVE_ID, "--limit", str(response["limit"]), "--json", *args], fetch)
        assert not stderr and code == expected, (code, expected, stdout[:160])
        return json.loads(stdout), calls

    invoke(dict(result, resource_id="wrong"), expected=6)
    invoke(dict(result, total=1, limit=2, records=[first, dict(first, _id=2)]), expected=6)
    invoke(dict(result, total=0, records=[]), expected=2)
    partial, _ = invoke(dict(result, limit=2))
    assert partial["meta"]["partial"] and partial["meta"]["missing_count"] == 1
    assert not partial["meta"]["paging_complete"]
    for field in ("Model_No", "Model No", "Model", "Model Number", "Model no"):
        fields = [dict(id=field if f["id"] == "Model_No" else f["id"]) for f in result["fields"]]
        result["fields"] = fields
        model = "AB/23 +X"
        record = dict(first)
        del record["Model_No"]
        record[field] = model
        response = dict(result, filters={field: model}, records=[record], total=1)
        out, calls = invoke(response, "--model", model)
        assert out["results"] == [record] and out["meta"]["paging_complete"]
        assert len(calls) == 3 and json.loads(parse_qs(urlparse(calls[-1]).query)["filters"][0]) == {field: model}
        invoke(dict(response, filters={}), "--model", model, expected=6)
        bad = dict(record, _id=2)
        bad[field] = "OTHER"
        mixed = dict(response, limit=2, total=2, records=[bad, record])
        out, _ = invoke(mixed, "--model", model)
        assert out["results"] == [record] and out["meta"]["skipped_count"] == 1
        assert out["meta"]["skipped"][0]["id"] == 2 and out["meta"]["partial"]
        invoke(dict(mixed, records=[record, record]), "--model", model, expected=6)
        result["fields"] = load("datastore-preview.json")["result"]["fields"]
    assert run_main(["preview", ACTIVE_ID, "--model", "  ", "--json"])[0] == 2
    invoke(dict(result, offset=1), expected=6)
    invoke(dict(result, total_was_estimated=True), expected=6)
    invoke(dict(result, fields=[{"id": "_id"}]), expected=6)
    package["result"]["resources"][0]["last_modified"] = "2001-02-03T11:00:00"
    stale, _ = invoke(dict(result, total=1))
    assert stale["meta"]["freshness"] == "stale" and stale["meta"]["partial"]
    import cli
    dryer = load("dryer.json")
    rows, page = cli.parse_preview({"success": True, "result": dryer}, dryer["resource_id"], 5,
                                   {"Model No": "HDHP10UVB1"})
    assert page["paging_complete"] and rows[0]["Labelled energy consumption (kWh/year)"] == "122"
    package["result"]["num_resources"] = 3
    code, stdout, _ = run_main(["package", "--json"], lambda url: package)
    meta = json.loads(stdout)["meta"]
    assert code == 0 and meta["total"] == 3 and meta["partial"] and not meta["paging_complete"], meta
    assert meta["package_missing_count"] == 1
    out, _ = invoke(result)
    assert out["meta"]["partial"] and out["meta"]["package_missing_count"] == 1
    code, _, _ = run_main(["preview", "432af5f4-17c3-496d-b9b7-b04738b31889", "--json"], lambda url: package)
    assert code == 6
    for bad_count in (True, "2", 1, None):
        package["result"]["num_resources"] = bad_count
        assert run_main(["package", "--json"], lambda url: package)[0] == 6
    package["result"]["num_resources"] = 3
    package["result"]["resources"].append({"id": "bad"})
    out, _ = invoke(result)
    assert out["meta"]["package_skipped_count"] == 1 and out["meta"]["partial"]


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        check_previews()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
