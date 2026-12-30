#!/usr/bin/env python3
"""Check recovery notices, explicit empty statements, filters and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/lists.html").read_text(encoding="utf-8")


def run(*args, source=PAGE, code=0, calls=1):
    output = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[source]) as fetch, redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert fetch.call_count == calls and data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["returned"] == len(data["results"])
        assert "unknown" in data["meta"]["warning"]
    return data


def check_restoration_order():
    moved = PAGE.replace("<b>Sunday 5 January 2:00 pm</b> - ", "").replace(
        "Other Road</b>.", "Other Road</b> at <b>Sunday 5 January 2:00 pm</b>.")
    row, = run("--find", "Other Road", source=moved)["results"]
    assert row["location"] == "Other Road" and row["restored_at_text"] == "Sunday 5 January 2:00 pm"
    assert row["text"].endswith("at Sunday 5 January 2:00 pm.")


def check_pagination():
    for link in ("<nav class='pagination'>2</nav>", '<link rel="alternate next" href="?page=2">'):
        run(source=PAGE.replace("</html>", link + "</html>"), code=6)


def checks():
    check_restoration_order()
    check_pagination()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL + "/")
        assert cli.lookup(["--section", "planned"])["results"][0]["kind"] == "empty_statement"
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL.rsplit("/", 1)[0])
        assert cli.lookup([])["error"]["code"] == 6
    page = PAGE.split("<li>")[0] + PAGE.rsplit("</li>", 1)[1]
    active = page.replace(f'<ul></ul>\n<p class="planned">{cli.EMPTY["planned"]}</p>',
                          "<ul><li><b>1 January</b> - Ōpononi outage</li></ul>")
    partial = run(source=active)
    assert partial["meta"]["partial"] and "resolved" in partial["meta"]["warning"]
    assert partial["meta"]["listed_notices"] == 1
    assert run("--find", "Opononi", source=active)["results"][0]["section"] == "planned"
    run("--find", "absent", source=active, code=6)
    assert run(source=page)["meta"]["partial"]
    run("--section", "resolved", source=page, code=6)
    for section, message in cli.EMPTY.items():
        assert run("--section", section, source=page)["results"][0]["text"] == message
    data = run()
    assert data["meta"]["total"] == 4 and data["meta"]["listed_notices"] == 2
    assert data["meta"]["latest_data"].startswith("2025-01-02")
    row, = run("--find", "opononi", "--section", "resolved")["results"]
    assert row["kind"] == "notice" and "Road & Example" in row["text"] and "2025" not in row["text"]
    for k, s in cli.EMPTY.items():
        assert run("--section", k)["results"] == [dict(kind="empty_statement", section=k, text=s)]
        run("--section", k, "--find", "water", code=2)
        old = f'<ul></ul>\n<p class="{k}">{s}</p>'
        active = PAGE.replace(old, "<ul><li><b>1 January</b> - Example outage</li></ul>")
        assert run("--section", k, source=active)["results"][0]["kind"] == "notice"
        run(source=PAGE.replace(s, ""), code=6)
        run(source=PAGE.replace(old, "<ul></ul>"), code=6)
    run("--section", "other", calls=0, code=2)
    run("--find", " ", calls=0, code=2)
    run("--find", "Missing", code=2)
    for bad in ("", PAGE[:-10], PAGE + PAGE, PAGE.replace("2025", "2099"), PAGE + '<a rel="next">',
                PAGE.replace("January", "Unknown"), PAGE.replace("Resolved", "Previous"),
                PAGE.replace("</li>", ""), PAGE.replace("<li>", '<li hidden>'),
                PAGE.replace("restored", "due")):
        run(source=bad, code=6)
    row, = run("--find", "Exāmple–Rd. and Example Dr Opononi")["results"]
    assert row["location"] == "Example Road & Example Drive Ōpononi"
    assert row["restored_at_text"] == "Monday 6 January 4:30 pm"
    assert row["text"].endswith("Ōpononi.")
    assert run("--find", "Other Rd")["results"][0]["location"] == "Other Road"
    for bad in (PAGE.replace("Other Road", ""), PAGE.replace("5 January", "bad date"),
                PAGE.replace("Other Road", "Other \ufffdRoad")):
        data = run("--section", "resolved", source=bad)
        assert data["results"] == [row]
        meta = data["meta"]
        assert meta["partial"] and meta["listed_notices"] == 1 and meta["skipped"] == 1
        assert "resolved notice 2" in meta["skipped_records"][0] and "Skipped 1" in meta["warning"]
        run("--find", "Other", source=bad, code=6)
    malformed = PAGE.replace('<ul></ul>\n<p class="planned">' + cli.EMPTY["planned"] + '</p>',
                             "<ul><li>1 January - Example outage</li><li>Undated</li></ul>")
    assert run("--section", "planned", source=malformed)["meta"]["skipped"] == 1
    run(source=cli.nzfetch.Blocked("403"), code=4)
    run(source=cli.nzfetch.FetchError("timeout"), code=5)
    assert run(source=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    import cli
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
