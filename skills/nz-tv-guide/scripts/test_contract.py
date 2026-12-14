#!/usr/bin/env python3
"""Deterministic repository and parser contract test for nz-tv-guide."""
from __future__ import annotations

import json
import sys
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
    fixture_html = (SKILL_DIR / "tests" / "fixtures" / "freeview_guide.html").read_text(encoding="utf-8")
    parser = cli.FreeviewGuideParser()
    parser.feed(fixture_html)

    # 1. HTML5 void <img> inside channel-nav must not trap parser and drop schedules.
    require(len(parser.channels) == 2, f"expected 2 channels, got {len(parser.channels)}")
    require(len(parser.schedules) == 2, f"expected 2 schedules after void <img>, got {len(parser.schedules)}")

    # 2. Nested <div>/<p> inside schedule-extra-info must not truncate programme description.
    first_item = parser.schedules[0][0]
    require(
        "Political thriller set in London." in (first_item.get("description") or ""),
        f"description dropped or truncated: {first_item.get('description')!r}",
    )
    second_item = parser.schedules[1][0]
    require(
        "National news." in (second_item.get("description") or "")
        and "Weather update." in (second_item.get("description") or ""),
        f"multi-paragraph description truncated: {second_item.get('description')!r}",
    )

    # 3. freeview_page sends ISO YYYY-MM-DD date param (not MM/DD/YYYY 00:00:00) and sorts non-numeric channel numbers safely.
    seen_params: list[dict] = []

    def fake_request_text(url, *, params=None, headers=None, timeout=25):
        seen_params.append(dict(params or {}))
        return fixture_html

    cli._freeview_cache.clear()
    with mock.patch.object(cli, "request_text", side_effect=fake_request_text):
        channels, programmes = cli.freeview_page("2026-12-15")
    require(seen_params == [{"date": "2026-12-15"}], f"expected ISO date param, got {seen_params!r}")
    require(len(channels) == 2 and len(programmes) == 2, f"unexpected parsed counts: {len(channels)}, {len(programmes)}")

    # 4. freeview_page fails closed when markup changes and 0 channels are parsed.
    cli._freeview_cache.clear()
    with mock.patch.object(cli, "request_text", return_value="<html><body>changed</body></html>"):
        failed = False
        try:
            cli.freeview_page("2026-12-16")
        except cli.CliError:
            failed = True
    require(failed, "empty Freeview markup should fail closed with CliError")

    # 5. Word-boundary matching prevents false-positive SPORT classifications.
    require(
        cli.classify_program("The Diplomat", "Political thriller") == "PROGRAM",
        f"The Diplomat misclassified as {cli.classify_program('The Diplomat', 'Political thriller')}",
    )
    require(
        not cli.matches_sport_code({"title": "Chef101", "synopsis": "Cooking show"}, "f1"),
        "Chef101 should not match f1",
    )
    require(
        cli.matches_sport_code({"title": "Formula 1: F1 Qualifying", "synopsis": ""}, "f1"),
        "real F1 programme should still match f1",
    )

    # 6. Punctuation-only query must not match every programme.
    require(
        not cli.matches_query({"title": "Evening Bulletin", "channel": "RNZ Live"}, "!!!"),
        "punctuation-only query must not match all rows",
    )

    # 7. Sky GraphQL missing or non-dict data/experience/channelGroup fails closed with CliError (not AttributeError).
    malformed_payloads = [
        {"data": {}},
        {"data": ["unexpected"]},
        {"data": {"experience": ["unexpected"]}},
        {"data": {"experience": {"channelGroup": ["unexpected"]}}},
        ["unexpected"],
    ]
    for bad_payload in malformed_payloads:
        cli._sky_channels_cache.clear()
        with mock.patch.object(cli, "sky_graph", return_value=bad_payload):
            try:
                cli.sky_channel_rows("all")
            except cli.CliError:
                pass
            else:
                raise AssertionError(f"malformed Sky channel payload should fail closed: {bad_payload!r}")
        cli._sky_program_cache.clear()
        with mock.patch.object(cli, "sky_graph", return_value=bad_payload):
            try:
                cli.sky_program_rows("all", "2026-12-15")
            except cli.CliError:
                pass
            else:
                raise AssertionError(f"malformed Sky schedule payload should fail closed: {bad_payload!r}")

    # 8. Linear channel with non-object slotsForDay or non-list slots fails closed with CliError.
    malformed_slots_payloads = [
        {"data": {"experience": {"channelGroup": {"channels": [
            {"__typename": "LinearChannel", "id": "1", "title": "TVNZ 1", "number": 1, "slotsForDay": ["unexpected"]}
        ]}}}},
        {"data": {"experience": {"channelGroup": {"channels": [
            {"__typename": "LinearChannel", "id": "1", "title": "TVNZ 1", "number": 1, "slotsForDay": []}
        ]}}}},
        {"data": {"experience": {"channelGroup": {"channels": [
            {"__typename": "LinearChannel", "id": "1", "title": "TVNZ 1", "number": 1, "slotsForDay": {"slots": "unexpected"}}
        ]}}}},
    ]
    for bad_payload in malformed_slots_payloads:
        cli._sky_program_cache.clear()
        with mock.patch.object(cli, "sky_graph", return_value=bad_payload):
            try:
                cli.sky_program_rows("all", "2026-12-15")
            except cli.CliError:
                pass
            else:
                raise AssertionError(f"malformed Sky slotsForDay should fail closed: {bad_payload!r}")

    # Valid null slotsForDay on a linear channel still returns an empty schedule.
    cli._sky_program_cache.clear()
    null_slots_payload = {"data": {"experience": {"channelGroup": {"channels": [
        {"__typename": "LinearChannel", "id": "1", "title": "TVNZ 1", "number": 1, "slotsForDay": None}
    ]}}}}
    with mock.patch.object(cli, "sky_graph", return_value=null_slots_payload):
        require(cli.sky_program_rows("all", "2026-12-15") == [], "null slotsForDay should return empty schedule")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except AssertionError as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
