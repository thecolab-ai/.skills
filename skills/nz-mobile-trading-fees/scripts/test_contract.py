#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import check_fixtures, FIXTURES, invoke
from contract_test import run_contract_test

if __name__ == "__main__":
    invoke("timaru", (FIXTURES / "timaru.html").read_text() + '<link rel="nofollow next" href="/part2">', code=6)
    assert cli.normalise("O\u0304torohanga") == "otorohanga"
    page = (FIXTURES / "otorohanga.html").read_text()
    changed = page.replace(" - ", " – ").replace("One Day", "One‑Day")
    changed = changed.replace("Temporary Permit", "Temporary‑Permit")
    data = invoke("“Ōtorohanga–District Council”", changed)
    assert len(data["results"]) == 3 and not data["meta"]["partial"]
    assert " – " in data["results"][0]["section"] and "One‑Day" in data["results"][-1]["charge"]
    assert cli.normalise("Tīmāru District") == "timaru"
    assert cli.normalise("Mackenzie’s") != "mackenzie"
    invoke("Timaru District District Council", "", code=2)
    for months in ("-3", "−3", "0"):
        damaged = invoke("Ōtorohanga", page.replace("3 months", months + " months"))
        assert damaged["meta"]["skipped_count"] == 1
        assert all("Temporary" not in row["charge"] for row in damaged["results"])
    first = next(line for line in page.splitlines() if "Annual Permit" in line)
    duplicate = page.replace(first, first + first.replace(" - ", " — "))
    result = invoke("Ōtorohanga", duplicate)
    assert result["meta"]["skipped_count"] == 2 and len(result["results"]) == 2
    check_fixtures()
    for council, (_, url) in cli.SOURCES.items():
        page = (FIXTURES / (council + ".html")).read_bytes()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "text/html", url + "/")):
            assert cli.fetch(url) == page.decode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page, "text/html", url + "?page=2")):
            result = cli.lookup([council])
            assert result["error"]["code"] == 6 and "Redirected" in result["error"]["message"]
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
