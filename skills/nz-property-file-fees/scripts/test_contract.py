#!/usr/bin/env python3
"""Exercise all three layouts, date boundaries and failure paths offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = {c: (ROOT / f"tests/fixtures/{c}.html").read_text(encoding="utf-8") for c in cli.SOURCES}


def run(council, *args, page=None, code=0, now=datetime(2026, 7, 1), failure=None):
    output = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = now
        assert cli.main([council, *args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    for name, date, amounts in (("tasman", "2026-07-01", ["50.00", "15.00", "30.00"]),
                                ("mackenzie", "2026/27", ["20.00", "25.00", "10.00"]),
                                ("tauranga", None, ["65.00"])):
        page = PAGES[name]
        data = run(name, page=page)
        meta = data["meta"]
        assert meta["paging_complete"] and meta["total"] == len(amounts)
        assert meta.get("latest_data") == date
        assert [row["amount_nzd"] for row in data["results"]] == amounts
        assert meta["source_url"] == cli.SOURCES[name][1] and meta["currency"] == "NZD"
        for bad in ("", page[:-10], page.replace("$", ""), page + '<a rel="next">', page + page,
                    page.replace("day", "month")):
            run(name, page=bad, code=6)
        if date:
            for day in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
                run(name, page=page, now=day, code=6)
            run(name, page=page.replace("</table>", "", 1), code=6)
    assert "freshness unknown" in meta["conditions"][0] and "10 days" in meta["conditions"][2]
    t = PAGES["tasman"]
    notes = run("Tasman", page=t)["meta"]["conditions"]
    assert "9 working days" in notes[2] and "2-3 working days" in notes[3] and "unknown" in notes[4]
    run("tasman", page=t.replace("$15", "$55", 1), code=6)
    run("tasman", page=t.replace("backlogs", "other"), code=6)
    m = PAGES["mackenzie"]
    assert "5-day" in run("mackenzie", page=m)["meta"]["conditions"][3]
    run("mackenzie", page=m.replace("Flashcard", "Other"), code=6)
    run("missing", code=2)
    run("tasman", "--page", "2", code=2)
    run("tasman", failure=cli.nzfetch.Blocked("403"), code=4)
    run("tasman", failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run("tasman", failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
