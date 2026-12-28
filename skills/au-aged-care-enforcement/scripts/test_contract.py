#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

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
import cli


def check_register():
    first = dict(A="Example PTY. LTD.", B="Hawke’s Bāy", C="00000000000", G="Registered",
                 I="Example", J="Victoria", K="3000")
    other = dict(A="Other", C="11111111111", G="Registered", J="Northern Territory", K="800")
    notice = dict(A=first["A"], C=first["C"], D="46370", I="Example", J="Detail")
    tabs = {1: {7: {"A": "Provider Register"}, 9: {"A": "Data compiled date:", "C": "23/12/26 as at 7:10 am"}},
            2: {1: cli.PROVIDER, 2: first, 3: other}, 6: {1: cli.NOTICE, 2: notice}}
    with patch.object(cli, "workbook", return_value=tabs) as book, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"", "", cli.URL)) as fetch:
        for invalid in ("ABN 00 000 00", "12–345", "..."):
            assert cli.run([invalid])["error"]["code"] == 2
        assert not fetch.called
        fetch.return_value = (b"", "", cli.URL + "?moved")
        assert cli.run(["--notices"])["error"]["code"] == 6 and not book.called
        fetch.return_value = (b"", "", cli.URL)
        assert cli.run(["Other"])["results"][0]["Postcode"] == "0800"
        # A spaced company number can be part of the published name.
        tabs[2][3] = dict(other, A="Other ACN 123 456 789")
        for fragment in ("123 456 789", "123 456", "23 456 7"):
            assert cli.run([fragment])["results"][0]["ABN"] == other["C"]
        assert cli.run(["ABN 123 456 789"])["error"]["code"] == 2
        tabs[2][3] = other
        for term in ("00 000 000 000", "ABN: 00–000–000–000", "example pty ltd", "Hawkes-Bay"):
            row, = cli.run([term])["results"]
            assert row["ABN"] == first["C"] and len(row["notices"]) == 1
            assert [row[k] for k in ("Suburb", "State", "Postcode")] == ["Example", "Victoria", "3000"]
        for odd in (dict(other, G=""), dict(other, C="bad"), dict(other, D="bad")):
            tabs[2][3] = odd
            partial = cli.run(["--notices"])
            assert partial["results"] == [row] and partial["meta"]["skipped_count"] == 1
            skipped, = partial["meta"]["skipped"]
            assert skipped["name"] == "Other" and skipped["row"] == 3 and skipped["sheet"] == cli.SHEETS[2]
            assert cli.run(["Other"])["error"]["code"] == 6
        broken = ET.fromstring('<sheet><row r="3"><c r="A3" t="s"><v>0</v></c>'
                               '<c r="D3" t="s"><v>99</v></c></row></sheet>')
        tabs[2][3] = cli.sheet(broken, ["Other"], table=True)[3]
        assert cli.run(["--notices"])["meta"]["skipped"][0]["reason"] == "Invalid string reference"
        tabs[2][3] = other
        tabs[2][4] = dict(other, A="Duplicate")
        partial = cli.run(["--notices"])
        assert partial["results"] == [row] and partial["meta"]["skipped_count"] == 2
        del tabs[2][4]
        for odd in (dict(notice, A="Mismatched"), dict(notice, D="bad"), dict(notice, C="22222222222")):
            tabs[6][3] = odd
            partial = cli.run(["--notices"])
            assert partial["results"] == [row] and partial["meta"]["skipped_count"] == 1
            assert partial["meta"]["skipped"][0]["sheet"] == cli.SHEETS[6]
        del tabs[6][3]
        tabs[6][2] = dict(notice, D="bad")
        assert cli.run(["--notices"])["error"]["code"] == 6
        retained = cli.run(["example"])
        assert retained["results"][0]["notices"] == [] and retained["meta"]["skipped_count"] == 1
        assert "incomplete" in retained["meta"]["scope"]


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        ((" ", "--json"), 2),
        (("--notices", "ZZ", "--json"), 2),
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


if __name__ == "__main__":
    check_register()
    assert not cli.age_warning(7)
    assert "This register is over 7 days old" in cli.age_warning(8)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    for sheet, headings in ((2, cli.PROVIDER), (6, cli.NOTICE)):
        try:
            list(cli.records({1: headings}, headings))
        except ValueError:
            continue
        raise AssertionError(f"Accepted header-only register sheet {sheet}")
    raise SystemExit(main())
