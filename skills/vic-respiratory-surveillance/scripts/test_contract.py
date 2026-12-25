#!/usr/bin/env python3
"""Offline tests for Victorian surveillance report completeness."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import audit_skill
import json
from smoke_test import document, fixture, link, sample


def reject(function, *args):
    try:
        function(*args)
    except (ValueError, zipfile.BadZipFile):
        return
    raise AssertionError("Invalid source accepted")


def check_errors():
    day = cli.date_of("11 December 2026")
    reject(cli.latest, "", day)
    reject(cli.latest, link(), cli.date_of("8 December 2026"))
    assert cli.latest(link(), cli.date_of("10 December 2026"))[0] == day
    def replay(today, data):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
                patch.object(cli.nzfetch, "fetch_text", return_value=link()), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(document(data), None, None)):
            clock.now.return_value = datetime.fromisoformat(today)
            return cli.run([])

    for today, expected in (("2026-12-10", "ahead"), ("2027-01-03", "old"), ("2027-01-25", "45 days old"), ("2026-12-09", "ahead")):
        meta = replay(today, sample())["meta"]
        assert expected in meta["warning"] and "85%" in meta["coverage"]
    punctuated = sample()
    punctuated["activity"]["RSV"] = "low."
    assert replay("2026-12-10", punctuated)["results"][-1]["disease_activity"] == "low"
    for level in (None, "not assessed"):
        incomplete = sample()
        if level:
            incomplete["activity"]["RSV"] = level
        else:
            del incomplete["activity"]["RSV"]
        data = replay("2026-12-10", incomplete)
        assert data["results"][-1]["disease_activity"] is None and data["results"][-1]["notified_cases"] == 141
        assert "RSV" in data["meta"]["warning"] and "ahead" in data["meta"]["warning"]
    conflict = cli.parse_report(document(sample(), "RSV activity is high."), day)
    assert conflict[0][-1]["disease_activity"] is None
    assert replay("2026-12-10", dict(sample(), as_at="11 December 2026"))["error"]["code"] == 6
    coverage = cli.parse_report(document(sample(), coverage=("90", "87")), day)[3]
    assert "Influenza: about 90%" in coverage and "RSV: about 87%" in coverage
    reject(cli.latest, link() + link("12 December 2026", "PDF"), cli.date_of("13 December 2026"))
    reject(cli.parse_report, b"PK", day)
    reject(cli.parse_report, document(sample()), cli.date_of("27 November 2026"))
    s = sample()
    s["counts"].pop("RSV")
    reject(cli.parse_report, document(s), day)
    s = sample()
    s["periods"][1] = s["periods"][0]
    reject(cli.parse_report, document(s), day)
    conflict = "There were 621 notified COVID-19 cases last week 29 Nov 2026 to 5 Dec 2026"
    reject(cli.parse_report, document(sample(), conflict), day)
    assert cli.run(["--bad", "--json"])["error"]["code"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            data = cli.run(["--json"])
            assert data["results"] == [] and data["error"]["code"] == code
            assert data["meta"]["retrieved_at"].endswith("Z")
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    check_errors()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
