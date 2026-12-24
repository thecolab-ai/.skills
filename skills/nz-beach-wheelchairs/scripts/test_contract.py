#!/usr/bin/env python3
"""Check notices, mat locations and partial retrieval failures offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
T, H, M = [(ROOT / "tests/fixtures" / (k + ".html")).read_text(encoding="utf-8")
           for k in ("tauranga", "horowhenua", "mats")]


def run(council, *pages, code=0):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages) as get, redirect_stdout(output):
        assert cli.main([council, "--json"]) == code
    data = json.loads(output.getvalue())
    assert get.call_count == len(pages)
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["partial"] and data["meta"]["latest_data"] is None
        assert data["meta"]["total"] == len(data["results"])
    return data


def checks():
    notice, other, mats = run("tauranga", T, M)["results"]
    assert "unavailable" in notice["text"][0] and "Bookings suspended." in notice["text"]
    assert "Other providers" in other["text"][0]
    assert mats["locations"] == ["North", "South", "East", "West"] and mats["source_url"] == cli.URLS["mats"]
    gear, hire = run("horowhenua", H)["results"]
    assert "rollators" in gear["text"][1] and "Levin" in hire["text"][0]
    run("elsewhere", code=2)
    for bad in ("", T[:-12], T.replace("<p>Bookings suspended.</p>", ""),
                T.replace("</html>", '<a rel="next">Next</a></html>')):
        run("tauranga", bad, code=6)
    for bad in (M.replace("East", "South"), M.replace("<li>North</li>", ""),
                M.replace("Background.", "Mats removed.")):
        run("tauranga", T, bad, code=6)
    run("horowhenua", H.replace("one.", "unavailable."), code=6)
    run("horowhenua", H.replace("How to book", "new"), code=6)
    run("tauranga", cli.nzfetch.Blocked("403"), code=4)
    run("horowhenua", cli.nzfetch.FetchError("timeout"), code=5)
    limited = run("tauranga", T, cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30" and limited["meta"]["source_url"] == cli.URLS["mats"]


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
