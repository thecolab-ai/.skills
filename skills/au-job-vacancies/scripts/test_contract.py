#!/usr/bin/env python3
"""Offline ABS vacancy CLI and data checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, TODAY, fixtures


def invoke(code, page=SAMPLE, state="qld", today=TODAY):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        clock.now.return_value = datetime.combine(today, datetime.min.time())
        assert cli.main(["--state", state, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"] == [dict(state="QLD", total=69.5, private=64.3, public=5.1)]
    invoke(2, state="unknown")
    for bad in ("", SAMPLE[:600], SAMPLE + SAMPLE, SAMPLE.replace("NSW", "NT", 1),
                SAMPLE.replace("original", "trend", 1), SAMPLE.replace("Aug-26", "May-26", 1),
                SAMPLE.replace("96.5", "np"), SAMPLE.replace("&#039;000", "units", 1),
                SAMPLE.replace("</table>", "", 1), SAMPLE.replace("Next Release", "Unknown")):
        invoke(6, bad)
    invoke(6, today=date(2027, 1, 14))
    invoke(6, today=date(2026, 9, 1))
    invoke(4, cli.nzfetch.Blocked("blocked"))
    invoke(5, cli.nzfetch.FetchError("timeout"))
    assert invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["sector_tables", "survey_dates", "state_filter", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
