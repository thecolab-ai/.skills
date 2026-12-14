#!/usr/bin/env python3
"""Deterministic repository and parser contract test for nz-road-closures."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_parser_tests() -> None:
    regions = [
        {"id": 1, "tas_id": 1, "name": "Northland", "slug": "northland", "published_page": True},
        {"id": 9, "tas_id": 2, "name": "Auckland", "slug": "auckland", "published_page": True},
        {"id": 10, "tas_id": 3, "name": "Waikato", "slug": "waikato", "published_page": True},
        {"id": 16, "tas_id": 9, "name": "Wellington", "slug": "wellington", "published_page": True},
        {"id": 21, "tas_id": 12, "name": "Canterbury", "slug": "canterbury", "published_page": True},
    ]

    # 1. Numeric region IDs must match exact ID/tas_id only, never substring-match 10, 16, 21, etc.
    matched_one = cli.match_region("1", regions)
    require(matched_one is not None, "match_region('1') returned None")
    matched_ids = [r["id"] for r in matched_one["regions"]]
    require(matched_ids == [1], f"match_region('1') leaked other regions: {matched_ids}")

    matched_ten = cli.match_region("10", regions)
    require(matched_ten is not None and [r["id"] for r in matched_ten["regions"]] == [10], f"match_region('10') wrong: {matched_ten}")

    # 1b. A number shared by one region's id (9=Auckland) and another region's tas_id (9=Wellington)
    #     must prefer the primary id match rather than silently selecting both regions; explicit
    #     tas:9 / tas=9 selects the TAS region, and non-colliding tas_id (12=Canterbury) still resolves.
    matched_nine = cli.match_region("9", regions)
    require(matched_nine is not None, "match_region('9') returned None")
    nine_ids = [r["id"] for r in matched_nine["regions"]]
    require(nine_ids == [9], f"match_region('9') collided across id and tas_id: {nine_ids}")

    matched_tas_nine = cli.match_region("tas:9", regions)
    require(matched_tas_nine is not None and [r["id"] for r in matched_tas_nine["regions"]] == [16], f"match_region('tas:9') wrong: {matched_tas_nine}")

    matched_tas_eq_nine = cli.match_region("tas=9", regions)
    require(matched_tas_eq_nine is not None and [r["id"] for r in matched_tas_eq_nine["regions"]] == [16], f"match_region('tas=9') wrong: {matched_tas_eq_nine}")

    matched_tas_only = cli.match_region("12", regions)
    require(matched_tas_only is not None and [r["id"] for r in matched_tas_only["regions"]] == [21], f"match_region('12') tas fallback wrong: {matched_tas_only}")

    # Name substring matching still works for text queries.
    matched_name = cli.match_region("well", regions)
    require(matched_name is not None and [r["id"] for r in matched_name["regions"]] == [16], f"match_region('well') failed: {matched_name}")

    # 2. Non-numeric last_updated_epoch must not crash event sorting with ValueError.
    fake_regions = {"features": [{"properties": {"id": 16, "tasId": 9, "name": "Wellington", "slug": "wellington"}}]}
    fake_delays = {
        "lastUpdated": 1797273914,
        "features": [
            {"properties": {"id": 1, "type": "warnings", "Location": "SH1", "LastUpdated": "not-an-epoch", "regions": [16]}},
            {"properties": {"id": 2, "type": "closures", "Location": "SH2", "LastUpdated": 1797273900, "regions": [16]}},
        ],
    }

    def fake_fetch(name: str):
        return fake_regions if name == "regions.json" else fake_delays

    with mock.patch.object(cli, "fetch_json", side_effect=fake_fetch):
        loaded = cli.load_events(region_query="Wellington")
    require(loaded["total_matches"] == 2, f"expected 2 events, got {loaded['total_matches']}")

    # 3. Malformed non-dict or non-list JSON payloads fail closed with CliError (not AttributeError).
    for bad_payload in ([], {"features": "bad"}, {"features": None}):
        with mock.patch.object(cli, "fetch_json", return_value=bad_payload):
            failed = False
            try:
                cli.load_regions()
            except cli.CliError:
                failed = True
        require(failed, f"load_regions did not raise CliError for {bad_payload!r}")

    # 4. print_regions handles None id cleanly without TypeError.
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.print_regions({"regions": [{"id": None, "tas_id": None, "name": "Unknown", "slug": "unknown"}]})
    require("Unknown" in buf.getvalue(), f"print_regions output missing name: {buf.getvalue()!r}")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
