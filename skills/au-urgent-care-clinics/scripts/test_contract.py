#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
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
        (("--state", "ZZ", "--json"), 2),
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


def check_practice():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def search(*args):
        with patch.object(cli, "fetch_json", side_effect=sample):
            return cli.run(list(args))

    row, = search("Octa Medical Centre", "--state", "nsw")["results"]
    assert row["practice"] == "Octa Medical Centre" and row["name"] == "Penrith Medicare UCC"
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "fetch_json", side_effect=sample):
        assert cli.main(["Albury"]) == 0
    assert "Border General Practice" in out.getvalue()
    features = sample[2]["features"]
    features[0]["attributes"].update(Clinic_Name="Albury (East) Medicare UCC", Practice=None)
    features[1]["attributes"]["Practice"] = "Octa Medical Centre (West)"
    assert [r["name"] for r in search("(")["results"]] == ["Albury (East) Medicare UCC"]
    features[1]["attributes"]["Address"] = None
    features[2]["attributes"]["EXTERNAL_LINK_ClinicWebsite"] = "not a link"
    result = search("Albury East", "--format", "geojson")
    assert result["features"][0]["properties"]["practice"] is None
    meta = result["meta"]
    assert meta["partial"] and meta["skipped_count"] == 1 and "ID 26 Penrith" in meta["skipped"][0]
    assert "Darwin" in meta["warning"] and "Skipped 1" in meta["warning"]
    features[1] = None
    assert "26" in search("Darwin")["meta"]["skipped"][0]
    assert search("Octa")["error"]["code"] == 6


def check_empty():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    info, index, features = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    full = [info, dict(index, objectIds=[]), dict(features, features=[])]
    with patch.object(cli, "fetch_json", side_effect=full):
        assert "error" not in cli.run(["Penrith"])
    with patch.object(cli, "fetch_json", side_effect=[*full[:2], dict(full[2], fields="offline")]):
        assert cli.run(["Penrith"])["error"]["code"] == 6
    full[2]["spatialReference"] = {"wkid": 3857}
    with patch.object(cli, "fetch_json", side_effect=full):
        assert cli.run(["Penrith"])["error"]["code"] == 6
    empty = [info, *json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())]
    with patch.object(cli, "fetch_json", side_effect=[*empty[:2], {"features": []}]):
        assert cli.run(["Penrith"])["error"]["code"] == 6
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_json", side_effect=empty):
            assert cli.main(["Penrith"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No clinics listed" in out.getvalue()
    features["features"][1]["attributes"]["Address"] = ""
    with patch.object(cli, "fetch_json", side_effect=[info, index, features]):
        assert cli.run(["Penrith"])["error"]["code"] == 6


def check_redirects():
    import cli
    from unittest.mock import patch

    url = cli.LAYER + "/query?where=1%3D1&returnIdsOnly=true&f=json"
    path, query = url.split("?")
    final = path + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", final)):
        assert cli.fetch_json(url) == {}
    for target in (path, path + "/other?" + query, url + "&" + query):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", target)):
            try:
                cli.fetch_json(url)
            except ValueError:
                continue
            raise AssertionError("Changed query accepted")


def check_legacy_fields():
    import cli
    from unittest.mock import patch

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    del sample[2]["features"][0]["attributes"]["Practice"]
    with patch.object(cli, "fetch_json", side_effect=sample):
        result = cli.run(["Ālbury"])
    assert result["results"][0]["practice"] is None
    assert result["meta"]["skipped_count"] == 0 and result["meta"]["partial"]
    assert "practice" in result["meta"]["warning"].lower()
    with patch.object(cli, "fetch_json", side_effect=sample):
        assert cli.run(["Border General Practice"])["error"]["code"] == 6


def check_arcgis_errors():
    import cli
    from unittest.mock import patch

    for status, code in ((503, 5), (429, 4), (400, 6)):
        with patch.object(cli, "fetch_json", return_value={"error": {"code": status}}):
            assert cli.run(["Albury"])["error"]["code"] == code


def check_bad_links():
    import cli
    from unittest.mock import patch

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    for url in ("https://example.org:invalid/path", r"https://example.org\path"):
        sample[2]["features"][0]["attributes"]["EXTERNAL_LINK_ClinicWebsite"] = url
        with patch.object(cli, "fetch_json", side_effect=sample):
            result = cli.run(["Albury"])
        assert result["results"][0]["website"] is None and result["meta"]["partial"]


if __name__ == "__main__":
    check_legacy_fields()
    check_arcgis_errors()
    check_bad_links()
    check_practice()
    check_redirects()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
