#!/usr/bin/env python3
"""Check council identifiers, shared numbers, notes, units and upstream failures."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/list.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["matched"] == 5
    assert "local requirements unknown" in meta["warning"] and meta["latest_data"] == "2026-12-22"
    assert "Not fully tested" in meta["testing_footnote"]
    first, second = run("--number", "03001")["results"]
    assert first["appliance"] != second["appliance"] and first["ecan_number"] == "03001"
    assert run("--find", "without", "--number", "03001")["results"] == [second]
    metro, = run("--find", "pioneer")["results"]
    assert metro["emission_g_per_kg"] == 0.72 and metro["nelson_number"] is None
    burner, = run("--number", "n0020")["results"]
    assert burner["ecan_number"] is None and burner["discrepancy"] and burner["efficiency_percent"] == 65
    note, = run("--find", "4000")["results"]
    assert "undetermined" in note["note"] and note["links"][0].endswith("phase-2/")
    extra = PAGE.replace("McKenzie", "McKenzie<p>&nbsp;</p>")
    assert run("--find", "McKenzie", page=extra)["results"] == [burner]
    for args in (["--find", "missing"], ["--find", " "], ["--page", "2"], ["--number", "3001"],
                 ["--number", "ABC!"], ["--number", "N0020", "--find", "4000"]):
        run(*args, code=2)
    for page in ("", PAGE[:-10], PAGE.replace("g/kg", "kg"), PAGE.replace("2026", "2029"),
                 PAGE.replace("073897", ""), PAGE.replace("67</td>", "bad</td>"),
                 PAGE.replace("</td>", "", 1), PAGE.replace("* Not fully", "Not fully"),
                 PAGE + '<a rel="next">',
                 PAGE + "<link href='?page=2' rel=next>", PAGE + '<a href="?page=2">Next</a>', PAGE + PAGE):
        run(page=page, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
