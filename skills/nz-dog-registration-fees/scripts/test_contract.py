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
    for name, total in (("upper-hutt", 8), ("whangarei", 6), ("horowhenua", 12)):
        page = PAGES[name]
        data = run(name, page=page)
        meta = data["meta"]
        assert meta["paging_complete"] and meta["total"] == len(data["results"]) == total
        assert meta["latest_data"] == "2026/2027"
        assert meta["source_url"] == cli.SOURCES[name][1] and meta["currency"] == "NZD"
        for bad in ("", page[:-10], page.replace("$", ""), page.replace("<td>", "<div>"),
                    page + '<a rel="next">', page + '<a href="/two"><span>Next</span></a>',
                    page.replace("</table>", "", 1), page + page,
                    page.replace("2026", "2025"), page.replace("GST inclusive", "unknown")):
            run(name, page=bad, code=6)
        for day in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
            other = run(name, page=page, now=day)["meta"]
            assert other["latest_data"] == "2026/2027" and "current fees unknown" in other["conditions"][-1]
    assert "1.5%" in data["meta"]["conditions"][1] and "50%" in data["meta"]["conditions"][-1]
    assert data["results"][1]["fee"] == "$21.00"
    run("horowhenua", page=page.replace("plus 50%", "plus 20%"), code=6)
    u = PAGES["upper-hutt"]
    upper = run("Upper–Hutt", page=u)
    assert "SO and SN" in upper["meta"]["conditions"][1]
    assert upper["results"][3]["late"] == "$43.00"
    run("upper-hutt", page=u.replace("AFTER", "BEFORE"), code=6)
    w = PAGES["whangarei"]
    rows = run("Whangārei", page=w)["results"]
    assert rows[0]["early"] == "$12.00" and "Pro rata" in rows[-1]["condition"]
    bad = w.replace("Sample definition", "", 1).replace("$12.00", "–")
    data = run("Whangārei", page=bad)
    assert data["meta"]["partial"] and "Pet (P)" in data["meta"]["conditions"][-1]
    assert data["results"][0]["early"] is None and data["results"][0]["late"] == "$13.00"
    assert data["results"][0]["explanation"] is None and data["results"][1:] == rows[1:]
    for name in PAGES:
        assert run(name, page=PAGES[name].replace("$", "", 1))["meta"]["partial"]
    for old in ("Pet (P)", "Discount fee", "colspan", "1 August"):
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
