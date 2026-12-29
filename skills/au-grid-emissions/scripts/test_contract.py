#!/usr/bin/env python3
"""Offline CDEII and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/summary.csv").read_text()
# Advance only through week one in the excerpt.
CSV = CSV.replace("2026/12/23", "2026/01/07")
NOW = datetime(2026, 1, 7, 16, tzinfo=cli.AEST)


def run(code, *args, data=CSV, now=NOW, error=None, final=cli.SOURCE_URL, human=False):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data.encode(), "text/csv", final),
                         side_effect=error) as fetch:
        actual = cli.main(list(args) if human else [*args, "--json"])
    assert actual == code, out.getvalue()
    if human:
        return out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == cli.SOURCE_URL
        assert payload["meta"]["total"] == len(data.splitlines()) - 3
    return payload


def fixtures():
    human = run(0, "--week", "1", "--region", "NSW", human=True)
    assert "2025-12-28 | NSW1" in human and "2026-01-03 | NSW1" in human
    run(6, data="\n".join(CSV.splitlines()[:2] + ["C,END OF REPORT,3"]))
    run(6, data="Maintenance in progress")
    run(6, final=cli.SOURCE_URL + "?page=2")
    run(6, final=cli.SOURCE_URL + "?maintenance=true")
    run(6, final="https://nemweb.com.au/Reports/Current/")
    run(0, final=cli.SOURCE_URL.replace("/Current/", "/CURRENT/"))
    payload = run(0)
    assert payload["meta"]["complete"] and payload["meta"]["total"] == 42
    assert payload["meta"]["issued_at"] == "2026-01-07T09:18:17+10:00"
    assert payload["meta"]["latest_data"] == "2026-01-03"
    assert len(payload["results"]) == 6 and payload["results"][0]["intensity_t_co2e_per_mwh"] == "0.558700"
    tas = run(0, "--region", "tas1")["results"][0]
    assert tas["emissions_t_co2e"] == "0.00000000" and tas["sent_out_mwh"] == "22370.35134836"
    older = run(0, "--region", "NEM", "--day", "2025-12-28")["results"][0]
    assert older["contract_year"] == 2026 and older["emissions_t_co2e"] == "216214.27299651"
    assert run(0, "--region", "“SĀ–1”")["results"] == payload["results"][3:4]
    week = run(0, "--week", "1", "--region", "New South Wales")["results"]
    assert len(week) == 7 and all(r["region"] == "NSW1" for r in week)
    assert week[0]["settlement_date"] == "2025-12-28" and week[-1] == payload["results"][1]
    run(2, "--week", "2")
    run(2, "--day", "2026-01-03", "--week", "1")
    broken = CSV.replace("0.558700", "nan")
    partial = run(0, data=broken)
    assert partial["results"] == payload["results"][1:] and not partial["meta"]["complete"]
    assert partial["meta"]["skipped"] == 1 and partial["meta"]["missing"] == ["2026-01-03 NEM"]
    assert "2026-01-03 NEM" in partial["meta"]["skipped_rows"][0]
    run(6, "--region", "NEM", data=broken)
    future = CSV.replace("2025/12/28", "2026/12/28", 1)
    partial = run(0, "--week", "1", "--region", "NEM", data=future)
    assert len(partial["results"]) == 6 and partial["meta"]["skipped"] == 1
    assert partial["meta"]["missing"] == ["2025-12-28 NEM"]
    assert partial["meta"]["latest_data"] == "2026-01-03"
    for bad in (CSV.replace("129137.14772639", ""), CSV.replace("2026,1,", "2026,2,", 1),
                CSV.replace("2025/12/28", "bad", 1), CSV.replace("2026,1,", "2025,1,", 1)):
        other = run(0, "--region", "SA1", data=bad)
        assert other["results"] == payload["results"][3:4] and other["meta"]["skipped"] == 1
    duplicate = run(0, data=CSV.replace("TAS1", "VIC1", 1))
    assert duplicate["meta"]["skipped"] == 2
    assert duplicate["meta"]["missing"] == ["2025-12-28 TAS1", "2025-12-28 VIC1"]
    run(2, "--region", "WA1")
    run(2, "--day", "2025-12-27")
    run(2, "--day", "2026-02-31")
    assert "Stale" in run(0, now=NOW + timedelta(days=11))["meta"]["warning"]
    run(6, now=NOW - timedelta(days=1))
    for bad in ("", CSV.rsplit("\n", 2)[0], CSV + CSV.splitlines()[-1], CSV.replace("REGIONID", "AREA"),
                CSV.replace("2025/12/28", "2025/12/27"), CSV.replace("2026/01/07", "2025/12/31")):
        run(6, "--region", "SA1", data=bad)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture CDEII settlement coverage, regions and errors")
