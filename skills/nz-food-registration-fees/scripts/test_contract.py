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
    groups = run("whangarei")["results"]
    assert len(groups) == 7 and "Levy" in groups[1]["conditions"] == groups[0]["conditions"]
    assert groups[0]["rows"][0]["fee"] == "$11.00 fixed fee" and groups[1]["rows"][0]["fee"] == "$12.00"
    assert groups[-2]["section"] == "Compliance and monitoring" and "Grading" in groups[-1]["section"]
    data = run("horowhenua")["results"][0]["rows"]
    assert data[-1]["fee"] == "Cost + 20%" and "*Applicable" in data[-1]["item"]
    assert data[4]["fee"] == "$10.00 per hour"
    t = run("tasman", today=datetime(2027, 6, 30))
    assert "Excluded" not in str(t) and t["meta"]["fee_rows"] == 8
    assert "additional site" in t["results"][0]["rows"][1]["fee"]
    run("missing", 2)
    for k, s in SAMPLES.items():
        run(k, 6, today=datetime(2027, 7, 1))
        run(k, 6, today=datetime(2026, 6, 30))
        for bad in ("", s[:-12], s + s[s.index("<table"):], s.replace("$10.00", ""),
                    s.replace("$10.00", "$10.0"), s + '<a rel="next">Next</a>'):
            run(k, 6, bad)
    for k, marker in (("tasman", "Other Registered Premises"), ("tasman", "48 hours"),
                      ("horowhenua", "*Applicable"), ("horowhenua", "Description"),
                      ("whangarei", "Amount"), ("whangarei", "collection fee")):
        run(k, 6, SAMPLES[k].replace(marker, ""))
    run("tasman", 4, cli.nzfetch.Blocked("403"))
    run("horowhenua", 5, cli.nzfetch.FetchError("timeout"))
    assert run("whangarei", 4, cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
