#!/usr/bin/env python3
"""Offline linepack and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/flags.csv").read_text()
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
        if payload["meta"]["complete"]:
            assert payload["meta"]["total"] == 12
    return payload


@patch.object(cli, "FACILITIES", {"540093", "540098", "540092", "523201"})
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
    payload = run(0)
    assert payload["meta"]["latest_data"] == "2026-12-25"
    assert payload["meta"]["first_gas_day"] == "2026-12-23"
    assert len(payload["results"]) == 12
    first = run(0, "--facility", "aplng pipeline")["results"][0]
    assert first["flag"] == "GREEN" and first["comment"] == "Linepack Restriction"
    assert first["last_updated"] == "2026-12-22T17:29:04+10:00"
    older = run(0, "--facility", "523201")["results"]
    assert len(older) == 3 and all(r["older_than_48h"] for r in older)
    amber = run(0, "--flag", "amber")
    assert amber["meta"]["returned"] == 6 and amber["results"][0]["comment"] is None
    run(0, now=NOW + timedelta(hours=7))
    run(2, "--facility", "UNKNOWN")
    run(2, "--flag", "yellow")
    no_red = (ROOT / "tests/fixtures/no-red.csv").read_text()
    day = datetime(2026, 12, 27, 5, tzinfo=cli.AEST)
    empty = run(0, "--flag", "RED", data=no_red, now=day)
    assert empty["results"] == [] and empty["meta"]["returned"] == 0
    assert "No RED flags" in empty["meta"]["warning"]
    with patch.object(cli, "now", return_value=day), redirect_stdout(io.StringIO()) as text, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(no_red.encode(), "text/csv", cli.SOURCE_URL)):
        assert cli.main(["--flag", "RED"]) == 0
    assert "No RED flags" in text.getvalue() and "0 of 12" in text.getvalue()
    run(6, "--flag", "RED", data=no_red.rsplit("\n", 2)[0], now=day)
    run(6, "--flag", "RED", data=no_red, now=day, final="https://nemweb.com.au/")
    assert "Stale" in run(0, now=NOW + timedelta(hours=8))["meta"]["warning"]
    run(6, now=NOW - timedelta(days=1))
    for bad in ("", CSV.rsplit("\n", 2)[0], CSV.replace("Flag", "Colour"),
                CSV.replace("540093", "888888"),
                CSV.replace("25 Dec", "26 Dec")):
        run(6, "--facility", "CRWP", data=bad)
    assert payload["meta"]["complete"]
    on_day = run(0, "--flag", "amber", "--day", "2026-12-24")["results"]
    assert len(on_day) == 2 and all(r["gas_day"] == "2026-12-24" for r in on_day)
    assert "2026-12-24" in run(0, "--day", "2026-12-24", "--flag", "red")["meta"]["warning"]
    run(2, "--day", "2026-12-26")
    run(2, "--day", "bad", data=header)
    for bad in (CSV.replace("AMBER", "UNKNOWN", 1), CSV.replace("CRWP", "RWP", 1),
                CSV.replace("CRWP", "CR�P", 1), CSV.replace("23 Dec 2026 11", "24 Dec 2026 11", 1),
                CSV.replace("23 Dec 2026 21:45:00,AMBER", "01 Jan 2027 21:45:00,AMBER", 1)):
        partial = run(0, "--facility", "CRWP", data=bad)
        assert not partial["meta"]["complete"] and len(partial["results"]) == 2
        assert "540098" in partial["meta"]["skipped"][0] and "Skipped 1" in partial["meta"]["warning"]
        run(6, "--flag", "red", data=bad)
        run(6, "--facility", "CRWP", "--day", "2026-12-23", data=bad)
    for bad in (CSV + CSV.splitlines()[-1], CSV.replace("25 Dec", "24 Dec", 1)):
        partial = run(0, data=bad)["meta"]
        assert len(partial["skipped"]) == 2 and not partial["complete"]
    with patch.object(cli, "now", return_value=NOW), redirect_stdout(io.StringIO()) as text, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/csv", cli.SOURCE_URL)):
        assert cli.main(["--day", "2026-12-23"]) == 0
    assert "partial file" in text.getvalue() and "540093" in text.getvalue()
    truncated = CSV.rstrip()[:-1]  # 13:57:49 cut to 13:57:4
    assert not run(0, data=truncated)["meta"]["complete"]
    run(6, "--flag", "red", data=truncated)
    # A duplicate on one day cannot corroborate an otherwise unverified identity.
    bad = CSV.replace("AMBER", "UNKNOWN", 1).replace("CRWP,540098,PIPE,24", "Other,540098,PIPE,24")
    duplicate = next(line for line in CSV.splitlines(True) if line.startswith("CRWP,540098,PIPE,24"))
    run(6, "--facility", "CRWP", data=bad + duplicate)
    reverse = "\n".join([CSV.splitlines()[0], *CSV.splitlines()[:0:-1]]) + "\n"
    rows = run(0, "--facility", "540093", data=reverse)["results"]
    assert [r["gas_day"] for r in rows] == ["2026-12-23", "2026-12-24", "2026-12-25"]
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
    fixtures()
    print("[PASS] fixture linepack facility coverage, flags and errors")
