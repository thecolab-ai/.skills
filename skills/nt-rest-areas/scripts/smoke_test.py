#!/usr/bin/env python3
"""Exercise the six table shapes offline and read all stops live."""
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
    row, blank, missing = sample["rows"]
    page = ('<html><!--\nPage generated: 24 December 2026 01:00:00\n-->'
            '<meta name="dcterms.modified" content="2025-11-13 10:20:41"><h1>Road rest stops in NT</h1>')
    for i, (_, section) in enumerate(cli.ROUTES):
        page += {0: "<h2>Stuart Highway</h2>", 4: "<h2>Other highways</h2>"}.get(i, "")
        page += f"<h3>{section}</h3><table><tbody>" + sample["header"]
        page += (row + blank + missing if not i else row.replace("Example Dam", f"Sample {i}"))
        page += "</tbody></table><script>toggle()</script>"
    page += "<h2>Contact</h2></html>"

    def run(*args, code=0, source=page, error=None, final=cli.URL):
        reply = (source.encode(), "text/html", final)
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 24, 1, 1, tzinfo=cli.NT)
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and not data["results"]
        return data

    for query in ("Mt Devils", "Mt. Devil's", "Mt Devil’s"):
        assert run("--stop", query, source=page.replace("Example Dam", "Mt. Devil's"))["results"]
    m = run()["meta"]
    assert m["returned"] == 8 and m["paging_complete"] and not m["partial"] and m["latest_data"] == "2025-11-13"
    assert m["page_generated"].endswith("+09:30")
    stops = run("--highway", "Stuart")["results"]
    assert len(stops) == 6 and stops[0]["stop"].endswith("(closed)")
    assert stops[0]["distance_text"] == ["North (23km)", "South (78km)"]
    assert stops[0]["facilities_and_notes"] == ["table", "no camping"]
    assert stops[1]["facilities_and_notes"] is stops[2]["facilities_and_notes"] is None
    assert run("--stop", "sample border")["results"] == stops[2:3]
    assert run("--highway", "barkly", "--stop", "dam")["meta"]["match"] == "no match"
    assert run("--stop", "ghost", final=cli.URL + "/")["meta"]["match"] == "no match"
    run("--stop", "ghost", final=cli.URL + "/archive", code=6)
    run("--highway", "unknown", code=2)
    run("--stop", " ", code=2)
    for change in (row.replace("km", "miles"), row.replace('headers="a"', 'headers="b"'),
                   row.replace("<tr>", "<tr hidden>"), row.replace("no camping", "<del>camping</del>"),
                   row.replace("Dam", "D\ufffdm"), row[4:-5], row * 2):
        bad = page.replace(row, change)
        m = run("--stop", "dam", source=bad, code=6)["meta"]
        assert m["total_parsed"] == 7 and m["partial"] and m["match"] == "unknown" and m["skipped_count"]
        assert "Darwin" in m["skipped"][0]
    assert run(source=page.replace(row, "<!--" + row + "-->"))["meta"]["returned"] == 7
    assert run(source=page.replace(row, row.replace("tr>", "TR>")))["meta"]["returned"] == 8
    for changed in ("", page[:-10], page.replace("Facilities", "Other"), page.replace("Victoria", "Test"),
                    page.replace("2025-", "2027-"),
                    page.replace("<tbody>", "<tbody hidden>"), page.replace("</html>", '<a rel="next"></a></html>')):
        run(code=6, source=changed)
    run(code=4, error=cli.nzfetch.Blocked("403"))
    run(code=5, error=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, error=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"
    return run(source=page.replace("24 December", "22 December"))


if __name__ == "__main__":
    exercise_fixtures()
    data = cli.lookup(argparse.Namespace(highway=None, stop=None))
    print("PASS", len(data["results"]), "stops", data["meta"]["latest_data"], data["meta"]["skipped"])
