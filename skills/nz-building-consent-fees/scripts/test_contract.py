#!/usr/bin/env python3
"""Exercise reduced council tables with substituted amounts, dates and errors."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {k: (ROOT / "tests/fixtures" / (k + ".html")).read_text(encoding="utf-8") for k in cli.SOURCES}
COUNTS = {"whangarei": [3, 4, 4, 4, 4, 2, 2, 2], "horowhenua": [4, 3, 3, 2]}


def run(name, code=0, source=None, today=datetime(2026, 7, 1)):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "COUNTS", COUNTS), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[SAMPLES.get(name) if source is None else source]) as get, \
            redirect_stdout(output):
        clock.now.return_value = today
        assert cli.main([name, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert get.call_count == int(name in cli.SOURCES)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["latest_data"] == "2026/2027" and data["meta"]["paging_complete"]
        assert data["meta"]["total"] == len(data["results"])
    return data


def checks():
    data = run("whangarei")
    assert data["meta"]["fee_rows"] == 8 and "portal charges" in data["meta"]["general_notes"]
    group = data["results"][1]
    row, = group["rows"]
    assert row["includes_pa"] == "$11.00" and row["includes_pim"] == "$12.00"
    assert row["estimated_inspections"] == "8" and "BRANZ" in group["notes"]
    assert data["results"][2]["rows"][0] == {"item": "Example band", "includes_pa": "$13.00"}
    data = run("horowhenua", today=datetime(2027, 6, 30))
    assert data["meta"]["fee_rows"] == 4 and "cap unknown" in data["meta"]["warning"]
    assert "reconciliation" in data["results"][0]["notes"]
    assert data["results"][1]["rows"][0]["fee"].endswith("$2,5000,000.00")
    run("missing", 2)
    for k, s in SAMPLES.items():
        run(k, 6, today=datetime(2027, 7, 1))
        run(k, 6, today=datetime(2026, 6, 30))
        for bad in ("", s[:-12], s.replace("<tr>", "", 1), s.replace("</html>", '<a rel="next"></a></html>')):
            run(k, 6, bad)
    for old, new in (("(includes PA)*", "(includes PIM)*"), ("$12.00", "missing"),
                     ("BRANZ Example", "missing"), (">8<", ">0<"), ("per inspection type", "")):
        run("whangarei", 6, SAMPLES["whangarei"].replace(old, new))
    for old in ("$20.00", "Fixed Initial Fee Notes", "reconciliation", "from 1 July"):
        run("horowhenua", 6, SAMPLES["horowhenua"].replace(old, ""))
    run("whangarei", 4, cli.nzfetch.Blocked("403"))
    run("whangarei", 5, cli.nzfetch.FetchError("timeout"))
    assert run("whangarei", 4, cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
