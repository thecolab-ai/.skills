#!/usr/bin/env python3
"""Offline NSW declarations report and CLI contract."""
import json
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("1299", "1295"), SAMPLE.replace("Disaster types", "Hazards"),
                SAMPLE.replace("2026-12-07", "2026-06-07"), SAMPLE.replace("2026-12-07", "2027-01-02"),
                SAMPLE.replace("<td>Blacktown</td>", "<td></td>"), SAMPLE + '<a rel="next">Next</a>'):
        try:
            cli.parse(bad, "2026-27", NOW.date())
        except ValueError:
            continue
        raise AssertionError("Invalid declarations accepted")
    for failure, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.RateLimited("429", retry_after="120"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=failure):
            code, data = invoke("--json")
            assert code == expected and not data["results"]
            if isinstance(failure, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    hostile_checks()
    report["checks"].append("annual_table")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
