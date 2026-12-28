#!/usr/bin/env python3
"""Offline pipeline flow and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/flow.csv").read_text()
NOW = datetime(2026, 12, 23, 22, tzinfo=cli.AEST)


def run(code, *args, data=CSV, now=NOW, error=None, final=cli.SOURCE_URL):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data.encode(), "text/csv", final),
                         side_effect=error) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == cli.SOURCE_URL
        assert payload["meta"]["returned"] == len(payload["results"])
    return payload


def rollover():
    # Exercise the production limits before the next gas day is published.
    header, row, *_ = CSV.splitlines()
    points = [row.replace("1808003", str(1808003 + i)) for i in range(599)]
    days = [(NOW.date() - timedelta(days=i)).strftime("%Y/%m/%d") for i in range(29, 0, -1)]
    report = "\n".join([header] + [point.replace("2026/12/21", day) for day in days for point in points])
    result = run(0, "--pipeline", "AGP", data=report, now=NOW + timedelta(hours=4))
    assert result["meta"]["latest_data"] == "2026-12-22"
    assert result["meta"]["file_rows"] == 29 * 599 and len(result["results"]) == 599


@patch.object(cli, "MIN_POINTS", 4)
@patch.object(cli, "MIN_DAYS", 2)
def fixtures():
    header = CSV.splitlines(keepends=True)[0]
    run(6, data=header.rstrip())
    run(6, data=header + "damaged\n")
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(header.encode(), "text/csv", cli.SOURCE_URL)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(flags) == 0
        assert "listed" in out.getvalue() and "unknown" in out.getvalue()
        if flags:
            empty = json.loads(out.getvalue())
            assert empty["results"] == [] and empty["meta"]["total"] == 0 and "error" not in empty
    run(6, data="Maintenance in progress")
    run(6, final=cli.SOURCE_URL + "?page=2")
    run(6, final="https://nemweb.com.au/Reports/Current/")
    run(6, final=cli.SOURCE_URL.replace("/Current/", "/CURRENT/"))
    run(6, final=cli.SOURCE_URL + "?report=other")
    morning = "\n".join(line for line in CSV.splitlines() if not line.startswith("2026/12/22,AGP,"))
    for key in ("agp", "580010"):
        meta = run(0, "--pipeline", key, data=morning)["meta"]
        assert meta["gas_day"] == meta["latest_data"] == "2026-12-21"
        assert meta["file_latest_day"] == "2026-12-22" and "2026-12-22" in meta["warning"]
    run(6, "--pipeline", "AGP", "--day", "2026-12-22", data=morning)
    assert run(0, data=morning)["meta"]["gas_day"] == "2026-12-22"
    payload = run(0, "--pipeline", "agp")
    assert payload["meta"]["complete"] and payload["meta"]["total"] == 4
    first, second = payload["results"]
    assert first["gas_day"] == "2026-12-22" and first["tj"] == "17.736"
    assert first["last_updated"] == "2026-12-23T12:45:52+10:00"
    assert second["direction"] == "RECEIPT" and second["tj"] == "25.073"
    assert run(0, "--day", "2026-12-21")["results"][0]["tj"] == "18.195"
    for flag in ("NIL", "OOR", "Not Available"):
        p = run(0, "--pipeline", "523201", data=CSV.replace("NIL", flag))
        assert not p["meta"]["complete"] and p["meta"]["flagged"] == 2
        assert all(r["tj"] is None and r["quality"] == flag for r in p["results"])
    assert run(0, data=CSV.replace("NIL", "OK"))["results"][-1]["tj"] == "0.000"
    p = run(0, data=CSV.rsplit("\n", 2)[0])
    assert not p["meta"]["complete"] and p["meta"]["missing"][0]["point_id"] == "1390029"
    run(2, "--pipeline", "UNKNOWN")
    run(2, "--day", "2026-12-20")
    assert "Stale" in run(0, now=NOW + timedelta(days=2))["meta"]["warning"]
    run(6, data="\n".join(line for line in CSV.splitlines() if not line.startswith("2026/12/21")))
    run(6, data="\n".join(line for line in CSV.splitlines() if "1390029" not in line))
    for quantity in ("", "NaN", "-3"):
        bad = CSV.replace("17.736", quantity)
        p = run(0, "--pipeline", "agp", data=bad)
        assert p["results"][0]["tj"] is None and p["results"][1] == second
        assert "invalid OK" in p["meta"]["warning"] and not p["meta"]["complete"]
        assert len(run(0, "--pipeline", "523201", data=bad)["results"]) == 2
    skew = CSV.replace("12:45:52", "22:01:00")
    assert run(0, "--pipeline", "AGP", data=skew)["meta"]["complete"]
    for bad in (CSV[:-10], CSV + CSV.splitlines()[-1], CSV.replace("NIL", "OLD", 1),
                CSV.replace("12:45:52", "23:59:59", 1), CSV.replace("2026/12/21", "bad", 1)):
        run(6, "--pipeline", "UNKNOWN", data=bad)
        meta = run(0, data=bad)["meta"]
        assert meta["omitted"] and "omitted" in meta["warning"]
    for bad in ("", CSV.splitlines()[0][:-1], CSV.replace("State", "Name"),
                CSV.replace("RECEIPT", "IN"),
                CSV.replace("/21,", "/20,"), CSV.replace("Mereenie", "Other", 1)):
        run(6, data=bad)
    for point in ("1808003", "“Chānnel—Island LP”"):
        selected = run(0, "--point", point, "--pipeline", "AGP", "--direction", "delivery")
        assert selected["results"] == [first] and selected["meta"]["complete"]
    assert run(0, "--pipeline", "AGP", "--direction", "receipt")["results"] == [second]
    shared = CSV.replace("Mereenie", "Channel Island LP")
    assert len(run(0, "--point", "Channel Island LP", data=shared)["results"]) == 2
    run(2, "--point", "1808003", "--direction", "RECEIPT")
    run(2, "--point", "’")
    run(2, "--direction", "in")
    damaged = CSV.replace("17.736,DELIVERY", "17.736,OLD")
    result = run(0, "--pipeline", "agp", data=damaged)
    assert result["results"] == [second] and result["meta"]["omitted"] == 1
    assert "1808003" in result["meta"]["warning"] and "2026/12/22" in result["meta"]["skipped"][0]
    fallback = run(0, "--point", "1808003", data=damaged)
    assert fallback["meta"]["gas_day"] == "2026-12-21" and "2026-12-22" in fallback["meta"]["warning"]
    run(6, "--point", "1808003", "--day", "2026-12-22", data=damaged)
    duplicate = run(0, data=CSV + CSV.splitlines()[-1])["meta"]
    assert duplicate["omitted"] == len(duplicate["skipped"]) == 2
    assert all("1390029" in s for s in duplicate["skipped"])
    truncated = CSV.rstrip()[:-1]  # 11:00:04 cut to 11:00:0
    result = run(0, data=truncated)
    assert result["meta"]["omitted"] == 1 and result["meta"]["missing"][0]["point_id"] == "1390029"
    run(6, "--point", "1390029", "--day", "2026-12-22", data=truncated)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    rollover()
    fixtures()
    print("[PASS] fixture connection flow, quality, coverage and errors")
