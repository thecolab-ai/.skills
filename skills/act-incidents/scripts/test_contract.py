#!/usr/bin/env python3
"""Offline ESA report and CLI contract."""
import json
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for bad in ("", "<rss/>", SAMPLE[:-12], SAMPLE.replace("Suburb:", "Area:"), SAMPLE.replace("IncidentType</", "Unknown</"),
                SAMPLE.replace("021201-23122026", "021200-23122026"), SAMPLE.replace("Actual", "Test"),
                SAMPLE.replace("2026-12-24T21", "2026-12-22T19"),
                SAMPLE.replace("21:49:16", "18:29:46"), SAMPLE.replace("21:49:16", "22:29:46"),
                SAMPLE.replace("149.1567792", "NaN"),
                SAMPLE.replace("<ns0:contentObject>", '<link rel="next"/><ns0:contentObject>')):
        try:
            cli.parse_feed(bad, NOW)
        except (ValueError, cli.ET.ParseError):
            continue
        raise AssertionError("Invalid snapshot accepted")
    for failure, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.RateLimited("429", retry_after="120"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=failure):
            code, data = invoke("--format", "geojson")
            assert code == expected and not data["results"]
            if isinstance(failure, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    hostile_checks()
    report["checks"].append("incident_points")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
