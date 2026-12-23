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
    for name, amounts in (("upper-hutt", ["101.00", "102.50", "30.00"]),
                          ("whangarei", ["120.00", "200.00", "10.00", "20.00"]),
                          ("horowhenua", ["160.00", "190.00", "110.00"])):
        page = PAGES[name]
        data = run(name, page=page)
        meta = data["meta"]
        assert meta["paging_complete"] and meta["total"] == len(amounts)
        assert meta["latest_data"] == ("2026-27" if name == "whangarei" else "2026-07-01")
        assert [row["amount_nzd"] for row in data["results"]] == amounts
        assert meta["source_url"] == cli.SOURCES[name][1] and meta["currency"] == "NZD"
        for bad in ("", page[:-10], page.replace("$", ""), page.replace("<td>", "<div>", 1),
                    page + '<a rel="next">', page.replace("</table>", "", 1), page + page):
            run(name, page=bad, code=6)
        for day in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
            run(name, page=page, now=day, code=6)
    assert "1.5%" in data["meta"]["conditions"][-1]
    assert "60%" in run("Upper Hutt", page=PAGES["upper-hutt"])["meta"]["conditions"][-1]
    w = PAGES["whangarei"]
    assert "Instalments" in run("Whangārei", page=w)["meta"]["conditions"][0]
    for old in ("Amount", "instalments only", "Miscellaneous"):
        run("whangarei", page=w.replace(old, "unknown"), code=6)
    run("missing", code=2)
    run("whangarei", "--page", "2", code=2)
    run("whangarei", failure=cli.nzfetch.Blocked("403"), code=4)
    run("whangarei", failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run("whangarei", failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
