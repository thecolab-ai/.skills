#!/usr/bin/env python3
"""Offline reserve and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
CSV = (ROOT / "tests/fixtures/reserves.csv").read_text()
NOW = datetime(2026, 12, 23, 22, tzinfo=cli.AEST)


def run(code, *args, data=CSV, now=NOW, error=None, final=cli.SOURCE_URL):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data.encode(), "text/csv", final),
                         side_effect=error) as fetch:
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
    assert payload["meta"]["latest_data"] == "2026-08-24T07:50:36+10:00"
    assert payload["meta"]["file_rows"] == 12 and len(payload["results"]) == 8
    lines = CSV.splitlines()
    reverse = "\n".join([lines[0]] + lines[:0:-1]) + "\n"
    assert run(0, data=reverse)["results"] == payload["results"]
    a, b = run(0, "--field", "MOOMBA")["results"]
    for term in ("Reids Dome", "Reid’s Dome"):
        result = run(0, "--field", term, data=CSV.replace(",Moomba,", ",Reid's Dome,"))
        assert len(result["results"]) == 2 and result["results"][0]["name"] == "Reid's Dome"
    future = lines[1].replace("750109,Moomba,850109", "999999,Future,999999")
    data = CSV + future.replace("31 Dec 2024", "01 Jan 2027") + "\n"
    partial = run(0, "--field", "Moomba", data=data)
    assert partial["results"] == [a, b] and partial["meta"]["partial"]
    assert "999999" in partial["meta"]["warning"] and partial["meta"]["file_rows"] == 13
    assert "future" in run(2, "--interest", "999999", data=data)["error"]["message"]
    assert run(0, "--interest", "999999", data=data, now=NOW.replace(year=2027, month=1, day=1))["results"]
    damaged = CSV.replace("26 Feb 2026 00:00:00", "", 1)
    assert run(0, "--field", "Moomba", data=damaged)["results"] == [b]
    assert "850109" in run(6, "--interest", "850109", data=damaged)["error"]["message"]
    padded = CSV.replace(",Moomba,", ", Moomba ,")
    assert run(0, "--field", " moOMba ", data=padded)["results"] == [a, b]
    assert a["developed_pj"]["2P"] == "2.100" and a["resources_2c_pj"] == "92.658"
    assert b["version"].startswith("2026-08-24") and b["resources_2c_pj"] == "0.000"
    assert run(0, "--field", "730008")["results"][0]["older_than_year"]
    assert run(0, "--interest", "830039")["results"][0]["nonmonotonic_estimates"] == ["developed"]
    assert [r["field_id"] for r in run(0, "--field", "Snowball")["results"]] == ["740403", "740412"]
    for value in ("", "NaN", "-2.100"):
        partial = run(0, "--field", "Moomba", data=CSV.replace("2.100", value))
        assert partial["meta"]["partial"] and partial["results"][0]["developed_pj"]["2P"] is None
        assert not partial["results"][1]["partial"]
    for args in (["--field", " "], ["--field", "missing"], ["--interest", "abc"],
                 ["--interest", "1"], ["--field", "730008", "--interest", "830009"]):
        run(2, *args)
    for bad in ("", CSV[:-1], lines[0][:-1] + "\n", CSV.replace("FieldName", "Name")):
        run(6, data=bad)
    for bad in (CSV + lines[-1] + "\n", CSV.replace("24 Aug 2026", "24 Aug 2027"),
                CSV.replace("31 Dec 2023", "31 Dec 2027"), CSV.replace("Scallop,", "Scallop")):
        assert run(0, data=bad)["meta"]["partial"]
    assert "Stale" in run(0, now=NOW + timedelta(days=367))["meta"]["warning"]
    assert a["expected_barriers_2c"] is None and a["maturity_2p"] is None
    cols = lines[2].split(",")
    cols[16:24] = ["On production", "On hold", "JAN-2026", "NOV-2033", "JUN-2026", "JAN-2035",
                   '"Technical, commercial"', "Deterministic"]
    context = ",".join(cols)
    report = CSV.replace(lines[2], context)
    row, = run(0, "--interest", "850109", data=report)["results"]
    assert (row["maturity_2p"], row["maturity_2c"]) == ("On production", "On hold")
    assert (row["min_date_2p"], row["max_date_2p"]) == ("JAN-2026", "NOV-2033")
    assert (row["min_date_2c"], row["max_date_2c"]) == ("JUN-2026", "JAN-2035")
    assert row["expected_barriers_2c"] == "Technical, commercial"
    assert row["resources_estimate_method"] == "Deterministic"
    run(6, "--interest", "850109", data=report + context.replace("On hold", "Pending") + "\n")
    damaged = run(0, "--field", "Moomba", data=report.replace("Technical", "T�chnical"))
    assert damaged["results"] == [b] and "850109" in damaged["meta"]["warning"]
    damaged = CSV.replace("27 Feb 2026 13:36:48", "27 Feb 2026 13:36:4", 1)
    assert run(0, "--field", "Moomba", data=damaged)["results"] == [b]
    # A padded ID must not leave the older submission in place.
    padded = CSV.replace("850109,0.699", " 850109 ,0.699")
    assert run(0, "--interest", "850109", data=padded)["results"] == [a]
    with patch.object(cli, "now", return_value=NOW), redirect_stdout(io.StringIO()) as text, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(report.encode(), "text/csv", cli.SOURCE_URL)):
        assert cli.main(["--interest", "850109"]) == 0
    assert all(value in text.getvalue() for value in ("On hold", "NOV-2033", "Technical, commercial", "Deterministic"))
    run(4, error=cli.nzfetch.Blocked("blocked"))
    failure = cli.nzfetch.FetchError("unavailable")
    failure.retry_after = "90"
    assert run(5, error=failure)["error"]["retry_after"] == "90"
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
    print("[PASS] fixture reserve estimates, dates and errors")
