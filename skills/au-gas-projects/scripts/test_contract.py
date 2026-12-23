#!/usr/bin/env python3
"""Offline project and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/projects.csv").read_text()
NOW = datetime(2026, 12, 23, 22, tzinfo=cli.AEST)


def run(code, *args, data=CSV, now=NOW, error=None):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()[:300]
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == cli.SOURCE_URL
    return payload


def fixtures():
    payload = run(0)
    assert payload["meta"]["latest_data"] == "2026-09-05T00:00:00+10:00"
    assert payload["meta"]["file_rows"] == 9 and len(payload["results"]) == 6
    selected = run(0, "--name", "port kembla")["results"]
    assert [r["stage"] for r in selected] == ["COMMITTED", "CANCELLED"]
    assert selected[0]["maximum_nameplate"] == "520.000" and selected[0]["related_ids"] == "520047"
    assert selected[1]["minimum_nameplate"] == "0.000" and "stand-alone" in selected[1]["comments"]
    row, = run(0, "--name", "sturt plateau", "--stage", "ended")["results"]
    assert row["name"] is None and row["earlier_names"] == ["Sturt Plateau Gas Plant"]
    assert row["planned_window_past"] and row["versions"] == 2
    row, = run(0, "--name", "640001")["results"]
    assert row["planned_to"] == "2025-04"
    assert run(0, "--name", "680004")["results"][0]["future_only"]
    assert not run(0, "--name", "680004", now=NOW + timedelta(days=14))["results"][0]["future_only"]
    row, = run(0, "--name", "620010", now=NOW - timedelta(days=365))["results"]
    assert row["stage"] == "COMMITTED" and row["next_effective"].startswith("2026-05-22")
    for args in (["--name", " "], ["--name", "missing"], ["--stage", "active"],
                 ["--name", "620010", "--stage", "committed"]):
        run(2, *args)
    for bad in ("", CSV[:-1], CSV.splitlines()[0] + "\n", CSV + CSV.splitlines()[-1] + "\n",
                CSV.replace("ProposedName", "Name"), CSV.replace("ENDED", "ACTIVE"),
                CSV.replace("2025-4", "2025-14"), CSV.replace("2025-4", "2022-10"),
                CSV.replace("57.000", "3.000"), CSV.replace("35.000", "nan")):
        run(6, "--name", "620010", data=bad)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    failure = cli.nzfetch.FetchError("unavailable")
    failure.retry_after = "90"
    assert run(5, error=failure)["error"]["retry_after"] == "90"
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture project versions, dates and errors")
