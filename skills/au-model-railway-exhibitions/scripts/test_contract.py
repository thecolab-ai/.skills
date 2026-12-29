#!/usr/bin/env python3
"""Exercise the diary layout with synthetic listings and a fixed clock."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/diary.html").read_text()


def run(*args, page=PAGE, final=cli.URL, code=0):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    sections = PAGE.split("</section>")
    blank = "</section>".join(sections[:2] + sections[4:])
    run(page=blank, code=6)
    data = run()
    first, second = data["results"]
    assert data["meta"]["latest_data"] == "2026-12" and data["meta"]["partial"]
    assert data["meta"]["unknown_hours"] == 1 and data["meta"]["total"] == 2
    assert second["start"] == second["end"] == "2027-02-13" and second["opening_hours"] is None
    assert first["town"] == "SAMPLE TOWN" and first["end"] == "2027-02-07"
    assert first["venue"] == "St. Mary’s Hall, 1 Sample Road"
    assert run("--venue", "Māry's–Hall", "--state", "vic")["results"] == [first]
    run("--venue", " ’ ", code=2)
    run("--venue", "absent", code=2)
    combined = PAGE.replace("2027. Hall.", "2027. Example Exhibition at PCYC, 2 Main Road, Example. Contact: Example.")
    assert run("--venue", "Main Road", page=combined)["results"][0]["venue"] == "PCYC, 2 Main Road, Example"
    entrance = PAGE.replace("2027. Hall.", "2027. Hall (entry via Example Street, Sample NSW. (Long weekend).")
    assert run("--venue", "Exāmple Street", page=entrance)["results"][0]["venue"] == (
        "Hall, entry via Example Street, Sample NSW")
    extra = entrance.replace("Sample NSW.", "Sample NSW) Free parking.")
    assert run(page=extra)["results"][1]["venue"] == "Hall, entry via Example Street, Sample NSW"
    phone = PAGE.replace("2027. Hall.", "2027. Town Hall, Phone 02.1234.5678.")
    assert run(page=phone)["results"][1]["venue"] == "Town Hall"
    for phrase in ("Example.", "Town Hall info@example.org.", "Town Hall 0123 456 789.", "Hall $10."):
        page = PAGE.replace("2027. Hall.", "2027. " + phrase)
        assert run(page=page)["results"][1]["venue"] is None
        assert run("--venue", "unlisted", page=page, code=6)["meta"]["unknown_venues"] == ["EXAMPLE"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL)), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main(["--town", "sample"]) == 0
    assert "St. Mary’s Hall" in out.getvalue()
    assert first["opening_hours"] == "9.30am-6pm (Sat), 10am-3pm (Sun)"
    data = run("--town", "Town", "--state", "vic", "--month", "2027-02")
    assert data["results"] == [first] and not data["meta"]["partial"]
    for k, v in (("--state", "USA"), ("--month", "2027-13"), ("--town", " "), ("--state", "SA"),
                 ("--month", "2027-03"), ("--town", "Convention")):
        run(k, v, code=2)
    assert "stale" in run(page=PAGE.replace("December", "August"))["meta"]["note"]
    for old, new in (("Expos", "sales"), ("</html>", ""), ("2026", "2027"),
                     ("</html>", '<a rel="next"></a></html>'), ("Copyright", ""), ("</section>", "")):
        run(page=PAGE.replace(old, new), code=6)
    for old, new in (("6-7,", "6-32,"), ("6-7,", "7-6,"), ("VIC", "XX"), ("6-7,", "<del>6-7,</del>")):
        page = PAGE.replace(old, new)
        data = run(page=page)
        assert data["results"] == [second] and data["meta"]["skipped"][0]["position"] == 1
        assert data["meta"]["skipped"][0]["town"] == "SAMPLE TOWN"
        run("--town", "SAMPLE", page=page, code=6)
    for bad in ("(Tue)", "(S�t)", ""):
        assert run(page=PAGE.replace("(Sat)", bad))["meta"]["unknown_hours"] == 2
    duplicate = PAGE.split("</section>")[2]
    data = run(page=PAGE.replace(duplicate, (duplicate + "</section>") + duplicate))
    assert data["meta"]["skipped_count"] == 2 and data["results"] == [second]
    assert all(r["town"] == "SAMPLE TOWN" for r in data["meta"]["skipped"])
    for extra in ('<link rel = "alternate NEXT" href="?p=2"></html>', '<a rel=next href="?p=2"></a></html>',
                  '<a href="?page=2">Next</a></html>'):
        run(page=PAGE.replace("</html>", extra), code=6)
    run(final=cli.URL.rstrip("/") + "/")
    run(code=6, final=cli.URL + "/other")
    run(page=cli.nzfetch.Blocked("403"), code=4)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(page=limited, code=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
