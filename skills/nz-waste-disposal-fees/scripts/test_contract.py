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
COUNTS = {"whangarei": [1, 2], "horowhenua": [1, 8, 2, 1, 1, 1], "tasman": [3]}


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
    a, b = run("whangarei")["results"]
    assert "post code" in a["conditions"] and "Re:Sort" in b["conditions"]
    assert "0.5m³" in b["rows"][0]["item"] and b["rows"][1]["fee"].endswith("per m³")
    data = run("horowhenua")
    levin = data["results"][1]["rows"]
    assert "General Waste Rate" in levin[0]["note"] and levin[-1]["fee"] == "$40.00 per tonne"
    assert levin[1]["green_waste"] == "$1.00" and levin[1]["general_waste"] == "$2.00"
    assert data["results"][2]["rows"][1]["fee"] == "$100.00 per tonne (Foxton) $25.00 per m³ (Shannon)"
    tasman = run("tasman", today=datetime(2027, 6, 30))
    assert tasman["meta"]["fee_rows"] == 2 and "150.00" not in str(tasman)
    run("missing", 2)
    for k, s in SAMPLES.items():
        run(k, 6, today=datetime(2027, 7, 1))
        run(k, 6, today=datetime(2026, 6, 30))
        for bad in ("", s[:-12], s.replace("<tr>", "", 1), s.replace("</html>", '<a rel="next"></a></html>')):
            run(k, 6, bad)
    for old, new in (("Green Waste", "General Waste"), ("$10.00", "missing"), ("EFTPOS only", ""),
                     ("<br>$25.00 per m³ (Shannon)", ""), ('colspan="2"', 'colspan="3"')):
        run("horowhenua", 6, SAMPLES["horowhenua"].replace(old, new))
    run("whangarei", 6, SAMPLES["whangarei"].replace("Re:Sort", "changed"))
    run("tasman", 6, SAMPLES["tasman"].replace("York Valley", "changed"))
    run("tasman", 4, cli.nzfetch.Blocked("403"))
    run("tasman", 5, cli.nzfetch.FetchError("timeout"))
    assert run("tasman", 4, cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
