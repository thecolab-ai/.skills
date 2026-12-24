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


def run(name, code=0, source=None, today=datetime(2026, 7, 1)):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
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
    assert data["meta"]["fee_rows"] == 7 and "Mileage" in data["meta"]["general_notes"]
    assert "actual cost" in data["meta"]["final_notes"] and "advance" in data["meta"]["warning"]
    assert data["results"][0]["rows"][1]["fee"] == "$10.00 (set fee)"
    assert "third parties" in data["results"][2]["notes"]
    data = run("horowhenua", today=datetime(2027, 6, 30))
    assert data["meta"]["fee_rows"] == 5 and "appeal" in data["meta"]["final_notes"]
    assert data["results"][0]["rows"][0]["fee"] == "$25.00 deposit"
    assert "processing system fee" in data["results"][2]["notes"]
    assert data["results"][2]["rows"][0]["fee"] == "$12.00 per hour"
    run("missing", 2)
    for k, s in SAMPLES.items():
        run(k, 6, today=datetime(2027, 7, 1))
        run(k, 6, today=datetime(2026, 6, 30))
        for bad in ("", s[:-12], s.replace("<tr>", "", 1), s.replace("</html>", '<a rel="next"></a></html>'),
                    s.replace("$12.00", "12"), s.replace("<td>", '<td rowspan="2">', 1)):
            run(k, 6, bad)
    for old in ("Amount", "third parties", "Hearings required", "DEPOSITS", "Mileage"):
        run("whangarei", 6, SAMPLES["whangarei"].replace(old, ""))
    for old in ("$25.00", "non-refundable", "processing system fee", "from 1 July", "remission"):
        run("horowhenua", 6, SAMPLES["horowhenua"].replace(old, ""))
    run("whangarei", 4, cli.nzfetch.Blocked("403"))
    run("whangarei", 5, cli.nzfetch.FetchError("timeout"))
    assert run("whangarei", 4, cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
