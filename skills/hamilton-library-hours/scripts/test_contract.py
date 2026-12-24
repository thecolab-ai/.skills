#!/usr/bin/env python3
"""Test Hamilton directory, displayed hours and conflicting notices offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "directory.html").read_text()
BRANCH = (FIXTURES / "branch.html").read_text()
HOLIDAY = (FIXTURES / "holiday.html").read_text()
MAP = ('<urlset xmlns="urn:example:sitemap">' + "".join(
    f"<url><loc>{url}</loc><lastmod>2026-12-14T12:39:11+13:00</lastmod></url>"
    for url in [cli.INDEX, cli.HOLIDAY, cli.INDEX + "/example", cli.INDEX + "/old"]) + "</urlset>")


def run(*args, expected=0, page=PAGE, detail=BRANCH, holiday=HOLIDAY, index=MAP, failure=None):
    old = BRANCH.replace("/example", "/old").replace("Example Library", "Example Library - Closed until further notice")
    pages = {cli.INDEX: page, cli.SITEMAP: index, cli.INDEX + "/example": detail, cli.INDEX + "/old": old,
             cli.HOLIDAY: holiday}
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=failure or (lambda url, **kw: pages[url])), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.INDEX and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    d = run()
    m = d["meta"]
    assert m["returned"] == m["total"] == 2 and not m["partial"] and m["paging_complete"]
    assert m["latest_data"].endswith("+13:00") and "3pm" in m["alerts"][0]["details"][0]
    assert "Closed until" in d["results"][1]["branch"] and d["results"][0]["address"] == "Example Road"
    assert "weekday_panel" not in d["results"][0]
    d = run("--branch", "WEST")
    row, = d["results"]
    assert len(row["weekday_panel"]) == 7 and row["weekday_panel"][0]["note"] == "Boxing Day (Observed)"
    assert row["weekday_panel"][3]["hours"] == "9.30am - 8pm"
    a, b = row["dated_notices"]
    assert a["date_label"].endswith("2027") and "disagree" in a["warning"] and not b["warning"]
    assert d["meta"]["partial"] and not d["meta"]["skipped"]
    d = run("--branch", "example", detail=BRANCH.replace("Sunday", "Monday"))
    assert d["meta"]["returned"] == 2 and d["meta"]["skipped_count"] == 1
    assert len(d["results"][0]["weekday_panel"]) == 6 and len(d["results"][1]["weekday_panel"]) == 7
    for bad in ("", "9.30am - pm", "<s>9.30am - 8pm</s>"):
        d = run("--branch", "west", detail=BRANCH.replace("9.30am - 8pm", bad))
        assert "Thursday" in d["meta"]["skipped"][0] and d["meta"]["partial"]
    assert run(index=MAP.replace("2026", "2024"))["meta"]["warnings"]
    assert run(index=MAP.replace("2026", "2028"))["meta"]["latest_data"] is None
    d = run(page=PAGE.replace("Example Road", ""))
    assert d["meta"]["skipped_count"] == 1 and d["meta"]["returned"] == 1
    for query in ("", "missing", "\u0304"):
        run("--branch", query, expected=2)
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">', PAGE.replace("Locations and hours", "Events")):
        run(page=page, expected=6)
    for detail in (BRANCH.replace("font-bold", "date"), BRANCH.replace("bg-hcl-mint", "other"), BRANCH[:-10]):
        run("--branch", "west", detail=detail, expected=6)
    run(holiday=HOLIDAY.replace("January", ""), expected=6)
    run(index=MAP[:-12], expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
