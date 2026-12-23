#!/usr/bin/env python3
"""Offline capacity and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/capacity.csv").read_text()
# Extend one real gas day to seven. Leave the actual update timestamps intact.
header, *rows = SAMPLE.splitlines()
CSV = "\n".join([header] + [r.replace(",2026/12/23,", f",2026/12/{day},")
                             for day in range(23, 30) for r in rows]) + "\n"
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
        assert payload["meta"]["total"] == 77 and payload["meta"]["paging_complete"]
    return payload


def fixtures():
    payload = run(0, data=CSV + rows[0].replace(",2026/12/23,", ",2026/12/30,") + "\n")
    assert payload["meta"]["latest_data"] == "2026-12-29"
    assert payload["meta"]["file_rows"] == 78 and len(payload["results"]) == 77
    selected = run(0, "--facility", "iona ugs", "--day", "0")["results"]
    assert [(r["direction"], r["capacity_tj"]) for r in selected] == [
        ("DELIVERY", "570.000"), ("RECEIPT", "155.000"), ("NONE", "24400.000")]
    assert selected[-1]["capacity_type"] == "STORAGE" and all(r["older_than_48h"] for r in selected)
    routes = run(0, "--facility", "540059", "--day", "6")["results"]
    assert len(routes) == 5 and routes[0]["capacity_tj"] == "0.000"
    assert routes[-1]["delivery"]["id"] == "1404079" and routes[-1]["gas_day"] == "2026-12-29"
    assert run(0, "--facility", "530040")["results"][0]["description"] == "Onshore Maintenance"
    run(0, now=NOW + timedelta(hours=7))
    run(2, "--facility", "UNKNOWN")
    run(2, "--day", "7")
    run(6, now=NOW + timedelta(hours=8))
    run(6, now=NOW - timedelta(days=1))
    for bad in ("", SAMPLE, CSV[:-1], CSV.rsplit("\n", 2)[0] + "\n", CSV + rows[-1] + "\n",
                CSV.replace("CapacityType", "Type"), CSV.replace("Longford", "", 1),
                CSV.replace("1404079", "-1", 1), CSV.replace("119.000", "nan", 1),
                CSV.replace("DELIVERY", "DOWN", 1), CSV.replace("1503.000", "", 1),
                CSV.replace("2026/12/23 18", "2026/12/24 18", 1)):
        run(6, "--facility", "530042", data=bad)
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
    print("[PASS] fixture capacity routes, dates and errors")
