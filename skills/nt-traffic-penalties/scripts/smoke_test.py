#!/usr/bin/env python3
"""Exercise the traffic penalty tables offline and read all offences live."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    row = sample["row"]
    page = ('<html><!--\nPage generated: 24 December 2026 01:00:00\n-->'
            '<meta name="dcterms.modified" content="2025-02-20 10:20:41">'
            '<h1>Traffic offence fines and demerit points</h1>')
    for group, section in cli.GROUPS.items():
        page += f"<h2>{section}</h2><table>"
        if group == "registration":
            page += sample["short"] + "<tbody>" + sample["short_row"]
        else:
            page += sample["header"] + "<tbody>" + row.replace("Example", group.title())
            if group == "speeding":
                page += row.replace("Example", "Another").replace(">7<", ">N/A<")
        page += "</tbody></table>"
    page += "<h2>Serious driving offences</h2><h2>Penalty units</h2></html>"

    def run(*args, code=0, source=page, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_text", return_value=source, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 24, 1, 1, tzinfo=cli.NT)
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and not data["results"]
        return data

    m = run("all")["meta"]
    assert m["returned"] == 9 and m["paging_complete"] and not m["partial"] and m["latest_data"] == "2025-02-20"
    assert m["page_generated"].endswith("+09:30")
    for group in cli.GROUPS:
        assert all(r["group"] == group for r in run(group)["results"])
    vehicle, = run("registration")["results"]
    assert vehicle["demerit_points_text"] is None and vehicle["fine_aud"] == "$1234"
    a, b = run("speeding")["results"]
    assert a["demerit_points_text"] == "7" and a["fine_aud"] == "$1,234"
    assert b["demerit_points_text"] == "N/A" and run("all", "--search", "another")["results"] == [b]
    assert run("all", "--search", "ghost")["meta"]["match"] == "no match"
    run("ghost", code=2)
    run("all", "--search", " ", code=2)
    speed = row.replace("Example", "Speeding")
    for change in (speed.replace("$1,234", ""), speed.replace('headers="a"', 'headers="b"'),
                   speed.replace("<tr>", "<tr hidden>"), speed.replace("7", "<del>7</del>"),
                   speed.replace("Speeding", "Sp\ufffdeding"), speed[4:-5], speed * 2):
        bad = page.replace(speed, change)
        m = run("all", source=bad)["meta"]
        assert m["total_parsed"] == 8 and m["partial"] and "speeding" in m["skipped"][0]
    hidden = page.replace(sample["short_row"], sample["short_row"].replace("<tr>", "<tr hidden>"))
    run("registration", code=6, source=hidden)
    assert run("all", source=hidden)["meta"]["partial"]
    assert run("all", source=page.replace(speed, "<!--" + speed + "-->"))["meta"]["returned"] == 8
    assert run("all", source=page.replace(speed, speed.replace("tr>", "TR>")))["meta"]["returned"] == 9
    for changed in ("", page[:-10], page.replace("Fine", "Other"), page.replace("Seat belt", "Test"),
                    page.replace("2025-", "2027-"), page.replace("24 December", "22 December"),
                    page.replace("<tbody>", "<tbody hidden>"), page.replace("</html>", '<a rel="next"></a></html>')):
        run("all", code=6, source=changed)
    run("all", code=4, error=cli.nzfetch.Blocked("403"))
    run("all", code=5, error=cli.nzfetch.FetchError("timeout"))
    assert run("all", code=4, error=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"


if __name__ == "__main__":
    exercise_fixtures()
    print("[PASS] fixture penalty tables and error handling")
    try:
        data = cli.lookup(argparse.Namespace(group="all", search=None))
    except cli.nzfetch.FetchError as exc:
        if isinstance(exc, cli.nzfetch.UnexpectedReply) or exc.refused_redirect:
            print("[FAIL] live", exc)
            raise SystemExit(1)
        print("[SKIP] live", cli.nzfetch.error_text(exc))
    except ValueError as exc:
        print("[FAIL] parser", exc)
        raise SystemExit(1)
    else:
        print("[PASS] live", len(data["results"]), "offences", data["meta"]["latest_data"], data["meta"]["skipped"])
