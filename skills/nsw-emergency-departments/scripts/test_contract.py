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
        (("a", "--json"), 2),
        (("1234", "--json"), 2),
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


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    from pathlib import Path
    from unittest.mock import patch
    import json
    import cli

    search, _, details = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    replies = iter([json.dumps(search).encode(), b'{"d":{"results":[{}],"results":[]}}', json.dumps(details).encode()])
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (next(replies), "application/json", url)):
        assert cli.run(["Westmead"]).get("error", {}).get("code") == 6

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty-search.json").read_bytes()
    endpoint = cli.API + "GetHospitalsPostcode"
    url = endpoint + "?searchTerm=Zzqxvvtest"
    for flags in (["--json"], []):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "application/json", url)),
              redirect_stdout(StringIO()) as out):
            assert cli.main(["Zzqxvvtest", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] == url and data["meta"]["retrieved_at"]
        assert "listed" in out.getvalue().lower()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = (empty, "application/json", endpoint + "/?searchTerm=Sample+Hospital")
        result = cli.run(["Sample Hospital"])
        assert result["results"] == [] and "error" not in result
        for final in (endpoint, endpoint + "?searchTerm=other", url + "&searchTerm=other",
                      cli.API + "GetHospitalDetails/209?searchTerm=Zzqxvvtest"):
            get.return_value = (empty, "application/json", final)
            assert cli.run(["Zzqxvvtest"])["error"]["code"] == 6
        for bad in (b"{}", b"", b"<html>Maintenance</html>", b'{"results":[],"next":2}',
                    b'[{"type":"maintenance"}]', b'[{"type":"hospital","hospitalName":null}]'):
            get.return_value = (bad, "application/json", url)
            assert cli.run(["Zzqxvvtest"])["error"]["code"] == 6


def check_hospital_lookup():
    import cli
    from unittest.mock import patch

    search, outage, details = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    info = details["hospitalDetails"][0]
    info.update(address="1 Example St", location="Example", postCode="NSW 2000", phone="00 0000 0000")
    for term, canonical, sent in (
        ("Rōyal–Prince Alfred", "Royal Prince Alfred Hospital", ["royal%20prince%20alfred"]),
        ("Children’s Hospital", "The Children's Hospital at Westmead", ["Children%27s%20Hospital"]),
        ("t's", "St Vincent's Hospital", ["t%27s"]),
        ("St Vincents", "St Vincent's Hospital", ["St%20Vincents", "vincent"]),
    ):
        info["hospitalName"] = search[0]["hospitalName"] = canonical
        replies = ([[]] if len(sent) == 2 else []) + [search, outage, details]
        with patch.object(cli, "fetch", side_effect=replies) as get:
            result = cli.run([term])["results"][0]
            assert [c.args[0].split("=")[-1] for c in get.call_args_list[:-2]] == sent
            assert result["hospital"] == canonical and result["address"] == info["address"]
            assert (result["location"], result["postcode"], result["phone"]) == ("Example", "NSW 2000", info["phone"])
    broken = dict(search[0], hospitalID=None, hospitalName="Broken Hospital")
    with patch.object(cli, "fetch", side_effect=[[broken, None, *search], outage, details]):
        doc = cli.run(["Vincent"])
        assert doc["results"][0]["waiting_after_triage"] == 5
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 2
        assert doc["meta"]["skipped"] == ["Broken Hospital", "suggestion 2"]
    damaged = dict(details, waitingDetails=[None, *details["waitingDetails"]],
                   hospitalDetails=[{"hospitalName": "Unknown"}, *details["hospitalDetails"]])
    with patch.object(cli, "fetch", side_effect=[search, outage, damaged]):
        result = cli.run(["Vincent"])
        assert result["meta"]["skipped"] == ["Unknown", "waitingDetails row 1"]
        assert result["results"][0]["waiting_after_triage"] == 5
    with patch.object(cli, "fetch", return_value=[*search, dict(broken, hospitalName="Vincent Clinic")]):
        assert cli.run(["Vincent"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=search):
        assert cli.run(["Unrelated"])["error"]["code"] == 6
    with patch.object(cli, "fetch", side_effect=[[], search]):
        empty = cli.run(["Other Vincents"])
        assert empty["results"] == [] and empty["meta"]["total"] == 0
        assert empty["meta"]["source_url"].endswith("Other%20Vincents")
    conflict = dict(search[0], hospitalID=None)
    with patch.object(cli, "fetch", side_effect=[[*search, conflict], outage, details]) as get:
        assert cli.run(["St Vincent's Hospital"])["error"]["code"] == 6
        assert get.call_count == 1
    for identifier in ("   ", True, ["D224"]):
        invalid = dict(details, hospitalDetails=[dict(info, facilityIdentifier=identifier)],
                       waitingDetails=[dict(details["waitingDetails"][0], facilityIdentifier=identifier)])
        with patch.object(cli, "fetch", side_effect=[search, outage, invalid]):
            assert cli.run(["Vincent"])["error"]["code"] == 6
    for bad in (dict(info, hospitalID=float(info["hospitalID"])), dict(info, districtName="   ")):
        with patch.object(cli, "fetch", side_effect=[search, outage, dict(details, hospitalDetails=[bad])]):
            assert cli.run(["Vincent"])["error"]["code"] == 6
    with patch.object(cli, "fetch", side_effect=cli.nzfetch.FetchError("timeout")):
        assert cli.run(["Vincent"])["error"]["code"] == 5
    with patch.object(cli, "fetch") as get:
        assert cli.run(["’A–"])["error"]["code"] == 2
        get.assert_not_called()


if __name__ == "__main__":
    check_hospital_lookup()
    check_empty_listing()
    import cli
    from unittest.mock import patch
    from datetime import timezone
    search, outage, details = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    for age in (7, 120):
        details["waitingDetails"][0]["totalDurationSinceLastUpdate"] = age
        now = datetime(2026, 12, 23, 14 if age == 7 else 11, 17, tzinfo=timezone.utc)
        with patch.object(cli, "fetch", side_effect=[search, outage, details]), patch.object(cli, "now", return_value=now):
            assert "Historical count" in cli.run(["Wéstmead"])["meta"]["scope"]
    raise SystemExit(main())
