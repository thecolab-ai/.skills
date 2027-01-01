#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture


def run(args, code, page=PAGE, final=None):
    output = StringIO()

    def fetch(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", url if final is None else final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["Tēplace"]
    data = run(search, 0)
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["also_listed_for"] == ["Other"]
    assert data["results"][0]["days_text"] == "Open 5 Days"
    assert run(["Demo Street"], 0)["meta"]["returned"] == 2
    expanded_address = PAGE.replace("1 Demo St.", "1 Demo Street")
    assert run(search, 0, expanded_address)["results"][0]["also_listed_for"] == ["Other"]
    assert run(["Other"], 0, expanded_address)["results"][0]["also_listed_for"] == ["Te Place"]
    for short, long in (("Rd", "Road"), ("Ave", "Avenue"), ("Cres", "Crescent")):
        assert run(["Main " + short], 0, PAGE.replace("Demo St.", "Main " + long))["meta"]["returned"] == 1
    assert run(["Mount–Place"], 0, PAGE.replace("Te Place", "Mt. Place"))["results"][0]["branch"] == "Mt. Place"
    missing = PAGE.replace("Tues-Sun 10am-3pm", "")
    partial = run(search, 0, missing)
    assert partial["results"] == data["results"]
    assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["card 2 (Other)"]
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["total"] == 2
    assert run(["Other"], 6, missing)["meta"]["skipped_count"] == 1
    # A duplicate branch is still ambiguous when one card lacks hours.
    repeated = missing.replace("Other", "Te Place").replace("1 Demo St.", "2 Main St")
    assert run(search, 6, repeated)["meta"]["skipped_count"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(missing.encode(), "", cli.BASE)), \
            redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
        assert cli.main([]) == 0
    assert "Headline Open 5 Days" in out.getvalue() and "Closed Public Holidays" in out.getvalue()
    assert "Skipped 1 card 2 (Other)" in err.getvalue()
    duplicate = PAGE.replace("</html>", PAGE[PAGE.index('<div class="location-card">'):].splitlines()[0] + "</html>")
    kept = run([], 0, duplicate)
    assert kept["meta"]["skipped_count"] == 2 and [r["branch"] for r in kept["results"]] == ["Other"]
    assert kept["results"][0]["also_listed_for"] == ["Te Place"]
    assert run([], 0, PAGE.replace("h4 address", "bad", 1))["meta"]["skipped"] == ["card 1 (Te Place)"]
    assert run([], 0, PAGE.replace('class="location"', 'class="other"', 1))["meta"]["skipped"] == [
        "card 1 (unnamed)"]
    assert run(["demo"], 0)["meta"]["returned"] == 2
    assert not run(search, 0, PAGE.replace("1 Demo St.", "2 Main St"))["results"][0]["warning"]
    run(["unknown"], 2)
    run([" "], 2)
    for old, new in (("location-card", "card"), ("h4 address", "address"),
                     ("</html>", ""), ("Other", "Te Place"), ("All Regions", '<a rel="next">')):
        run(search, 6, PAGE.replace(old, new))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    page = PAGE.split('<div class="location-card">')[0] + "</html>"
    run([], 6, page)
    run([], 6, PAGE.replace("All Regions", "All Regions<!--").replace("</html>", "--></html>"))
    run([], 6, PAGE.replace("</html>", "<a rel='next'>Next</a></html>"))
    run([], 6, final=cli.BASE + "/other")
    run([], 0, final=cli.BASE + "/")
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["listed hours", "address conflicts", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
