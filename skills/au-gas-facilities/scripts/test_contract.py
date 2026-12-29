#!/usr/bin/env python3
"""Check reporting gaps separately from measured zero."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/facilities.csv").read_text()
NOW = datetime(2026, 12, 23, 16, tzinfo=cli.AEST)


def ask(code, *args, data=CSV, current=NOW, error=None, final=cli.SOURCE_URL):
    with patch.object(cli, "now", return_value=current), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data.encode(), "text/csv", final),
                         side_effect=error):
        out = cli.lookup(list(args))
    assert out["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert out["error"]["code"] == code and out["results"] == [], out
    else:
        assert len(out["results"]) == out["meta"]["returned"] > 0
    return out


def fixtures():
    header = CSV.splitlines(keepends=True)[0]
    ask(6, "production", data=header.rstrip())
    ask(6, "production", data=header + "damaged\n")
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(header.encode(), "text/csv", cli.SOURCE_URL)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(["production"] + flags) == 0
        assert "listed" in out.getvalue() and "unknown" in out.getvalue()
        if flags:
            empty = json.loads(out.getvalue())
            assert empty["results"] == [] and empty["meta"]["total"] == 0 and "error" not in empty
    ask(6, "production", data="Maintenance in progress")
    ask(6, "production", final=cli.SOURCE_URL + "?page=2")
    ask(6, "production", final="https://nemweb.com.au/Reports/Current/")
    ask(6, "production", final=cli.SOURCE_URL.replace("/Current/", "/CURRENT/"))
    ask(6, "production", final=cli.SOURCE_URL + "?report=other")
    damaged = CSV.replace("2026/12/22 08:49:38", "")
    result = ask(0, "lng", data=damaged)
    assert result["meta"]["partial"] and "530040" in result["meta"]["note"]
    assert "2026/12/21" in result["meta"]["note"] and len(result["meta"]["skipped"]) == 1
    ask(6, "production", "--facility", "530040", "--day", "2026-12-21", data=damaged)
    out = ask(0, "production")
    assert out["meta"]["measure"] == "Supply" and not out["meta"]["partial"]
    assert [r["quantity_tj"] for r in out["results"]] == ["634.870", "419.518"]
    row, = ask(0, "power", "--facility", "mortlake ps", "--state", "vic")["results"]
    assert row["quantity_tj"] == "47.866" and row["updated_at"].endswith("+10:00")
    assert ask(0, "industrial")["results"][0]["quantity_tj"] == "12.787"
    lng = ask(0, "lng", "--facility", "544272", "--day", "2026-12-21")
    assert lng["meta"]["gas_day"] == "2026-12-21" and lng["results"][0]["quantity_tj"] == "1488.405"
    missing = CSV.replace("419.518", "")
    one = ask(0, "production", data=missing)
    assert one["meta"]["partial"] and one["meta"]["missing_or_incomplete"][0]["facility"] == "Longford"
    older = ask(0, "production", "--facility", "530040", data=missing)
    assert older["meta"]["gas_day"] == "2026-12-21" and "2026-12-22" in older["meta"]["note"]
    ask(6, "production", "--facility", "530040", "--day", "2026-12-22", data=missing)
    morning = "".join(line for line in CSV.splitlines(True) if not line.startswith("2026/12/22,QCLNG"))
    previous = ask(0, "lng", data=morning)["meta"]
    assert previous["gas_day"] == "2026-12-21" and previous["latest_data"] == "2026-12-22"
    assert "provisional" in previous["note"]
    ask(6, "lng", "--day", "2026-12-22", data=morning)
    gap = CSV[:CSV.rfind("2026/12/22,Woleebee Creek")]
    partial = ask(0, "production", data=gap.replace("419.518", "0.000"))
    assert partial["meta"]["partial"] and partial["results"][0]["quantity_tj"] == "0.000"
    ask(2, "power", "--facility", "Longford")
    ask(2, "production", "--state", "WA")
    ask(2, "power", "--day", "2026-02-31")
    ask(2, "lng", "--day", "2025-01-01")
    ask(2, "power", "--page", "2")
    assert "Stale" in ask(0, "production", current=NOW.replace(day=25))["meta"]["note"]
    ask(6, "production", current=NOW.replace(day=22))
    for bad in ("", CSV[:-6], CSV.replace("Supply", "Unknown"), CSV.replace("PROD", "UNKNOWN")):
        ask(6, "production", data=bad)
    for bad in (CSV.replace("PROD", "UNKNOWN", 1),
                CSV.replace("419.518", "NaN"), CSV.replace("419.518", "-1"), CSV + CSV.splitlines(True)[1]):
        ask(6, "production", "--facility", "unknown", data=bad)
        assert ask(0, "production", data=bad)["meta"]["skipped"]
    for location in ("“Cūrtis—Island”", "540030"):
        plant, = ask(0, "lng", "--location", location)["results"]
        assert plant["location"] == "Curtis Island" and plant["location_id"] == "540030"
    assert ask(0, "power", "--location", "Regional VIC")["meta"]["matched"] == 2
    ask(2, "lng", "--location", "’")
    ask(2, "lng", "--location", "Adelaide")
    ask(6, "lng", data=CSV.replace("LocationId", "Unknown"))
    damaged = CSV.replace("Longford,", "Longf�rd,", 1)
    result = ask(0, "production", "--location", "Longford Hub", data=damaged)
    assert result["results"][0]["quantity_tj"] == "419.518"
    assert "530040" in result["meta"]["skipped"][0]
    conflict = next(line for line in CSV.splitlines(True) if "419.518" in line)
    result = ask(0, "production", data=CSV + conflict.replace("419.518", "1.000"))
    assert len(result["meta"]["skipped"]) == 2 and result["meta"]["returned"] == 1
    assert all("530040" in s for s in result["meta"]["skipped"])
    # A bad seconds field must not turn 08:53:17 into 08:53:01.
    damaged = CSV.replace("08:53:17", "08:53:1")
    ask(6, "production", "--facility", "530040", "--day", "2026-12-22", data=damaged)
    # Location is reported per day. A change must not hide a newer reading.
    moved = CSV.replace(conflict, conflict.replace("Longford Hub,530015", "Gippsland,590009"))
    for data in (moved, "\n".join([moved.splitlines()[0], *moved.splitlines()[:0:-1]]) + "\n"):
        latest, = ask(0, "production", "--facility", "Longford", data=data)["results"]
        assert latest["quantity_tj"] == "419.518" and latest["location"] == "Gippsland"
        assert ask(0, "production", "--location", "590009", data=data)["results"] == [latest]
        previous = ask(0, "production", "--location", "Longford Hub", data=data)
        assert previous["meta"]["gas_day"] == "2026-12-21"
        ask(6, "production", "--location", "530015", "--day", "2026-12-22", data=data)
    conflicting = CSV + conflict.replace("Longford Hub,530015", "Gippsland,590009")
    assert len(ask(0, "production", data=conflicting)["meta"]["skipped"]) == 2
    with patch.object(cli, "now", return_value=NOW), redirect_stdout(io.StringIO()) as text, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(CSV.encode(), "text/csv", cli.SOURCE_URL)):
        assert cli.main(["production", "--location", "530015"]) == 0
    assert "Longford Hub 530015" in text.getvalue()
    ask(4, "power", error=cli.nzfetch.Blocked("blocked"))
    ask(5, "power", error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert ask(4, "power", error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture supply, demand, gaps and malformed reports")
