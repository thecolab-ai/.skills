#!/usr/bin/env python3
"""Exercise all live ACT heavy vehicle schedules in one request."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    source = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = "<html><main><h1>Heavy vehicle registration fees</h1>"
    for (group, credit), title in cli.SECTIONS.items():
        page += f"<h2>{title}</h2>"
        if title in source:
            page += "".join(source[title])
            if credit:
                page += "<p>Fee components breakdown</p>"
                for heading, items in [
                    ("Roads component", ["Short combination prime mover with 2 axles"]),
                    ("Motor accident injuries insurance provider component", ["NRMA", "APIA", "AAMI", "GIO"]),
                ]:
                    page += f"<table><tr><th>{heading}</th></tr>"
                    page += "".join(f"<tr><td>{item}</td></tr>" for item in items) + "</table>"
            page += "</div>"
    page += "</main></html>"

    def run(args="prime-mover --credit 0", code=0, change=None, error=None):
        output = io.StringIO()
        if change:
            assert change[0] in page
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli, "ZoneInfo", return_value=timezone.utc,
                             side_effect=cli.ZoneInfoNotFoundError() if code == 3 else None), \
                patch.object(cli, "fetch_text", return_value=page.replace(*change) if change else page,
                             side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main(["--json", *args.split()]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and not data["results"]
        return data

    base = run()
    assert base["meta"]["latest_data"] == "2026-07-01" and not base["meta"]["partial"]
    assert base["results"][0]["fees_aud"]["3 months"] == "$841.00"
    nrma = run("prime-mover --credit 100 --search nrma")
    assert len(nrma["results"]) == 1 and nrma["results"][0]["fees_aud"]["3 months"] == "$874.50"
    assert run("dolly")["results"][-1]["fees_aud"]["6 months"] == "$45.00"
    assert run("dolly --search xyz", 2)["meta"]["match"] == "no match"
    for bad in ["missing", "dolly --credit 0", "truck", "truck --credit 10", "dolly --search !!!"]:
        run(bad, 2)
    same = run(change=("$868.10", "$841.00"))
    assert same["results"][0]["same_amount_as_another_provider"] == ["3 months"]
    row = source[cli.SECTIONS["prime-mover", "0"]][4]
    for broken in (row.replace("r1c1", "r1c2"), row.replace("$", ""), row.replace("$", "\ufffd"),
                   row.replace("<tr>", "<tr hidden>"), row[4:-5], row + row, "<del>" + row + "</del>",
                   "<!--" + row + "-->"):
        m = run(change=(row, broken))["meta"]
        assert m["returned"] == 3 and m["partial"] and m["skipped_count"] > 0, broken
    assert run(change=("Short combination", "Other combination"))["meta"]["partial"]
    for bad in [("2026", "2027"), ("6 months", "8 months"), ("</html>", ""),
                ("</html>", '<a rel="next">Next</a></html>'), ("<tbody>", "<tbody hidden>")]:
        run(code=6, change=bad)
    for key, args in [(("prime-mover", "0"), "prime-mover --credit 0"),
                      (("prime-mover", "100"), "prime-mover --credit 100"),
                      (("dolly", None), "dolly")]:
        title = cli.SECTIONS[key]
        for tag, end in [("<del>", "</del>"), ("<span hidden>", "</span>"),
                         ("<script>", "</script>"), ("<style>", "</style>"),
                         ('<span style="visibility:collapse">', "</span>")]:
            change = (f"<h2>{title}</h2>", f"<h2>{tag}{title}{end}</h2>")
            run(args, 6, change=change)
            unaffected = "dolly" if key[1] else "prime-mover --credit 100"
            assert not run(unaffected, change=change)["meta"]["partial"]
        for wrapper in ("<div hidden>", '<div style="visibility: collapse">', "<div hidden><div></div>"):
            heading = f"<h2>{title}</h2>"
            run(args, 6, change=(heading, wrapper + heading + "</div>"))
    for rel in ("rel=next", "rel = 'next'", 'REL="alternate NEXT"'):
        run(code=6, change=("</html>", f"<a {rel}>Next</a></html>"))
    run(code=6, change=("<main>", "<main hidden>"))
    run(code=3)
    run(code=4, error=cli.nzfetch.Blocked("403"))
    run(code=5, error=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, error=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"


if __name__ == "__main__":
    exercise_fixtures()
    today = datetime.now(cli.ZoneInfo("Australia/Sydney")).date()
    live = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=18, max_bytes=1_000_000)
    count = 0
    for key in cli.SECTIONS:
        date, definition, rows, skipped = cli.parse(live, *key, today)
        assert not skipped, skipped
        count += len(rows)
    print("PASS", date, count, "rows in", len(cli.SECTIONS), "schedules")
