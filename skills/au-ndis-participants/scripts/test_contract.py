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
        (("lga", " ", "--json"), 2),
        (("sa2", "Bruce", "--state", "ZZ", "--json"), 2),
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


def check_smoke_output():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import smoke_test

    success = {"results": [{"sa2_code": "801011002"}]}
    failure = {"error": {"code": 5, "message": "timeout"}}
    for reply, marker in [(success, "[PASS] live"), (failure, "[SKIP] network error timeout")]:
        with patch.object(smoke_test, "check_fixtures"), patch.object(smoke_test.cli, "run", return_value=reply), \
                redirect_stdout(StringIO()) as output:
            smoke_test.main()
        assert "[PASS] fixture" in output.getvalue() and marker in output.getvalue()
        assert ("[PASS] live" in output.getvalue()) == (reply is success)


def check_areas():
    import cli
    from datetime import date
    from unittest.mock import patch

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def lookup(*args, body=None):
        data = (body or sample[args[0]]).encode()
        with patch.object(cli, "resolve", return_value=(cli.PAGE, date(2026, 9, 30), len(data))), \
                patch.object(cli, "read", side_effect=[b"<html></html>", data]):
            return cli.run(list(args))

    row, = lookup("lga", "--state", "Victōria", "--district", "Bār’won")["results"]
    assert row["area"] == "Colac-Otway (S)" and row["participants"] == "850"
    assert lookup("lga", "--district", "Barwon", "Colac–Otway")["results"] == [row]
    assert lookup("lga", "--state", "VIC", "Colac")["results"] == [row]
    assert lookup("lga", "Colac–Otway", "--district", "Barwon")["results"] == [row]
    assert lookup("lga", "Colac", "--district", "Other")["error"]["code"] == 2
    assert len(lookup("lga", "--district", "Other")["results"]) == 2
    for args in (["lga"], ["lga", "--district", " ’ "], ["sa2", "Aranda", "--district", "ACT"]):
        assert lookup(*args)["error"]["code"] == 2

    raw = sample["lga"]
    spaced = raw.replace("Central Coast", "Central\u00a0Coast")
    row, = lookup("lga", "Central Coast", "--district", "Central Coast", body=spaced)["results"]
    assert row["participants"] == "13489" and "\u00a0" in row["area"]
    sa2 = sample["sa2"]
    other = sa2 + "30SEP2026,MIS,Other,Missing area,<11\n"
    assert lookup("sa2", "other", body=other)["results"][0]["participants"] == "<11"
    # One SA2 can have rows in two states in the same quarter.
    split = sa2 + "30SEP2026,NSW,801011001,Aranda,<11\n"
    assert len(lookup("sa2", "801011001", body=split)["results"]) == 2
    clash = split + "30SEP2026,ACT,801011001,Aranda East,123\n"
    partial = lookup("sa2", "801011001", body=clash)
    assert [r["state"] for r in partial["results"]] == ["NSW"]
    assert partial["meta"]["skipped_count"] == 2
    assert lookup("sa2", "801011001", "--state", "ACT", body=clash)["error"]["code"] == 6
    assert lookup("sa2", "801011001-")["error"]["code"] == 2
    short = lookup("lga", "Cambridge", body=raw.replace(",14663", ""))
    assert "Logan" in short["meta"]["skipped_records"][0] and short["results"][0]["participants"] == "509"
    partial = lookup("lga", "ACT", body=raw.replace("<11", "N/A"))
    assert [r["participants"] for r in partial["results"]] == ["12833"]
    assert partial["meta"]["skipped_count"] == 2
    assert "TAS - Other" in partial["meta"]["skipped_records"][0]
    assert "ACT - Other" in partial["meta"]["warning"]
    assert lookup("lga", "Other", body=raw.replace("<11", "N/A"))["error"]["code"] == 6
    duplicate = raw.splitlines(keepends=True)[1]
    assert lookup("lga", "ACT", body=raw + duplicate)["meta"]["skipped_count"] == 1
    conflict = raw + duplicate.replace("12833", "123")
    assert lookup("lga", "ACT", body=conflict)["meta"]["skipped_count"] == 2
    assert lookup("lga", "Unincorporated", body=conflict)["error"]["code"] == 6
    damaged = sample["sa2"].replace("801011001", "BAD")
    result = lookup("sa2", "Canberra Airport", body=damaged)
    assert result["results"][0]["participants"] == "<11" and "Aranda" in result["meta"]["warning"]
    assert lookup("sa2", "Aranda", body=damaged)["error"]["code"] == 6
    assert lookup("lga", "ACT", body=raw.replace("ACT - Other", '"broken'))["meta"]["skipped_count"] == 1


def check_redirects():
    import cli
    import re
    from unittest.mock import patch

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    path = cli.ROOT + "/media/4237/download"

    def lookup(raw, final, end="</html>"):
        page = re.sub(r"CSV [\d.]+KB", f"CSV {len(raw)/1024}KB", sample["html"])
        listing = ("<html>" + page + end).encode(), "", cli.PAGE + "/"
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[listing, (raw, "", final)]):
            return cli.run(["lga", "Cambridge"])

    data = sample["lga"].encode()
    assert lookup(data, path + "?attachment=")["results"][0]["participants"] == "509"
    for end in ("<link rel='next' href='?page=2'></html>", "<a rel='nofollow next' href='?page=2'></a></html>", ""):
        assert lookup(data, path + "?attachment", end)["error"]["code"] == 6
    header = data.splitlines(keepends=True)[0]
    assert lookup(header, path + "?attachment")["error"]["code"] == 6
    for final in (path, path.replace("4237", "4319") + "?attachment"):
        assert lookup(data, final)["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_areas()
    check_smoke_output()
    import cli
    from datetime import date
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    assert cli.resolve(sample["html"], "lga", date(2027, 5, 1))[1] == date(2026, 9, 30)
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
