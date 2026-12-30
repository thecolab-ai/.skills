#!/usr/bin/env python3
"""Verify consultation labels, date consistency and paging offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


def check_fixtures():
    page = (FIX / "finder.html").read_text()
    notice = (FIX / "notice.html").read_text()
    detail = ["--detail", "regulatory-policy/natural-health-products"]

    def run(args=(), code=0, pages=(page,)):
        output = io.StringIO()
        with patch.object(cli, "today", return_value="2026-12-24"), redirect_stdout(output), \
                patch.object(cli, "fetch_text", side_effect=pages), patch.object(cli.time, "sleep") as sleep:
            actual = cli.main([*args, "--json"])
            if len(pages) == 2:
                sleep.assert_called_once_with(5)
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["retrieved_at"].endswith("Z") and info["source_url"].startswith(cli.BASE)
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["returned"] == len(data["results"])
        assert not info["returned"] or info["latest_data"] == "2026-11-02"
        return data

    result = run()
    a, b = result["results"]
    expired = run(pages=[page.replace("Opened", "Closes")])
    assert "stale" in expired["meta"]["note"] and a["id"] in expired["meta"]["note"]
    assert a["state"] == "open" and a["closing_date"] is None
    assert b["opening_date"] is None and b["state"] == "closed"
    assert result["meta"]["paging_complete"]
    row, = run(detail, pages=[page, notice])["results"]
    assert row["opening_date"] == "2026-10-06" and row["closing_date"] == "2026-11-02"
    last = page.replace("2 results. Page 1 of 1", "32 results. Page 2 of 2")
    run(["--page", "2", "--keyword", "A & B"], 6, [last])
    empty = (FIX / "empty.html").read_text()
    field, = [line for line in empty.splitlines() if 'id="basic_search_text"' in line]
    field = field.replace("zzqxwv89137", "A &amp; B")
    last = last.replace("<html>", "<html>" + field)
    run(["--page", "2"], 6, [last])  # Unrequested keyword still active.
    status, = [line for line in empty.splitlines() if '<select name="st"' in line]
    run(code=6, pages=[page.replace("<html>", "<html>" + status)])
    m = run(["--page", "2", "--keyword", "A & B"], pages=[last])["meta"]
    assert not m["paging_complete"] and m["listing_url"].endswith("?keyword=A+%26+B&b_start=30")
    run(["--status", "closed"], 6)
    for args in (["--detail", "unknown"], ["--status", "new"], ["--keyword", " "],
                 ["--page", "0"], ["--page", "2"]):
        run(args, 2)
    args = ["--keyword", "zzqxwv89137", "--status", "open"]
    # Past the end, the Hub returns an empty list and repeats the last page number.
    past = empty.replace("<p>No results found</p>",
                         '<p class="cs-results-count">88 results</p>88 results. Page 3 of 3')
    run([*args, "--page", "4"], 2, [past])
    single = past.replace("88 results", "1 result").replace("3 of 3", "1 of 1")
    assert run([*args, "--page", "2"], 2, [single])["message"] == "Only 1 page listed"
    run([*args, "--page", "3"], 6, [past])
    run([*args, "--page", "4"], 6, [past.replace("88 results", "1 result", 1)])
    run(["--keyword", "absent"], 6, [empty])
    run(["--keyword", "zzqxwv89137", "--status", "closed"], 6, [empty])
    run(["--keyword", "zzqxwv89137"], 6, [empty])
    run(["--status", "open"], 6, [empty])
    run([*args, "--page", "2"], 2, [empty])
    for bad in ("<!--<p>No results found</p>-->", "<script>No results found</script>",
                "<p>No results found</p>Unavailable", "<p>No results found</p><a rel='next'></a>",
                "0 results. Page 1 of 1", "2 results. Page 1 of 1"):
        run(args, 6, [empty.replace("<p>No results found</p>", bad)])
    for old, new in (("</html>", ""), ("2 results", "3 results"),
                     ("2026", "2029"), ("cs-date-delta", "date")):
        run(code=6, pages=[page.replace(old, new)])
    for old, new in (("Opened", "Closed"), ("medsafe", "../other"), ("November 2026", "November 2029"),
                     ("cs-date-delta", "date"), ("data-consultation-state", "unknown"),
                     ("Survey", "�"), ("Survey", "&#xfffd;")):
        broken = page.replace(old, new, 1)
        partial = run(pages=[broken])
        m = partial["meta"]
        assert partial["results"] == [b], old
        assert m["partial"] and not m["paging_complete"] and m["skipped_count"] == 1
        assert "suspected adverse" in m["skipped"][0]
    run(code=6, pages=[page.replace(b["id"], a["id"])])
    card = page[page.index("<li "):page.index("</li>") + 5]
    conflict = page.replace("2 results", "3 results").replace("</ul>", card.replace("2 November", "1 November") + "</ul>")
    partial = run(pages=[conflict])
    assert partial["results"] == [b] and partial["meta"]["skipped_count"] == 2
    run(["--detail", a["id"]], 6, [conflict])
    excerpt = '<div class="col-md-9"><span>Topic &amp; scope...</span> <a class="text-nowrap">More</a></div>'
    sample = page.replace("</h2>", "</h2>" + excerpt, 1).replace("Closed", "Closes")
    item, = run(pages=[sample])["results"]
    assert item["summary"] == "Topic & scope..."
    run(detail, 6, [sample])
    with patch.object(cli, "fetch_text", return_value=sample), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Topic & scope..." in out.getvalue() and "Skipped 1" in out.getvalue() and b["title"] in out.getvalue()
    run(detail, pages=[page, notice.replace("Natural health", "“Nātural–health”")])
    run(args, 6, [empty.replace("<p>No results found</p>", "<template><p>No results found</p></template>")])
    run(args, 6, [empty.replace("<main", "<h1>Service unavailable</h1><main")])
    run(code=6, pages=[page.replace("<html>", "<html><h1>Service unavailable</h1>")])
    run(args, 6, [empty.replace("<main", "�<main")])
    upcoming = empty.replace('value="open" selected="selected"', 'value="open"').replace(
        'value="forthcoming"', 'value="forthcoming" selected="selected"')
    run(["--status", "forthcoming", "--keyword", "zzqxwv89137"], pages=[upcoming])
    selector, = [line for line in upcoming.splitlines() if '<select name="st"' in line]
    future = page.replace("<html>", "<html>" + selector).replace('state="open"', 'state="forthcoming"')
    future = future.replace('state="closed"', 'state="forthcoming"').replace("Opened", "Opens").replace("Closed", "Opens")
    with patch.object(cli, "today", return_value="2026-10-01"), patch.object(cli, "fetch_text", return_value=future):
        notices = cli.lookup(["--status", "forthcoming"])["results"]
        assert len(notices) == 2 and all(r["opening_date"] == "2026-11-02" for r in notices)
    for old, new in (("2 Nov", "1 Nov"), ("6 Oct", "6 Dec"), ("Natural", "Other"),
                     ("secondary-date", "unknown"), ("Closed", "Closes")):
        run(detail, 6, [page, notice.replace(old, new)])
    run(detail, 5, [page, cli.nzfetch.FetchError("timeout")])
    run(code=4, pages=[cli.nzfetch.Blocked("challenge")])
    assert run(code=4, pages=[cli.nzfetch.RateLimited("HTTP 429", retry_after="25")])["retry_after"] == "25"


def check_empty():
    blank = (FIX / "empty.html").read_text()
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_text", return_value=blank):
            assert cli.main(["--keyword", "zzqxwv89137", "--status", "open"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No consultations listed" in out.getvalue()


def check_redirects():
    body = (FIX / "empty.html").read_bytes()
    path = cli.FINDER
    args = ["--status", "open", "--keyword", "zzqxwv89137"]
    good = path + "?keyword=zzqxwv89137&st=open"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", good)):
        assert cli.lookup(args)["meta"]["returned"] == 0
    for bad in (path + "?st=open", path + "?keyword=zzqxwv89137", good + "&b_start=30",
                good.replace("zzqxwv89137", "other"), good.replace("?", "/other?")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", bad)):
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    from datetime import datetime, timezone
    assert datetime(2026, 12, 31, 11, tzinfo=timezone.utc).astimezone(cli.NZ).date().isoformat() == "2027-01-01"
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("health_consultations")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
