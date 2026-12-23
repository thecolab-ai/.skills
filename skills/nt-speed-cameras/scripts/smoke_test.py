#!/usr/bin/env python3
"""Exercise fixed camera fixtures and read the complete public table."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ('<html><meta name="dcterms.modified" content="2026-04-27 08:57:56" />'
            '<h1>Locations of speed and red light cameras</h1><h2>Fixed camera locations</h2>'
            '<table><thead><tr>')
    page += "".join(f'<th id="c{i}">{name}</th>' for i, name in enumerate(sample["columns"]))
    page += "</tr></thead><tbody>"
    rows = ["<tr>" + "".join(f'<td headers="c{i}">{v}</td>' for i, v in enumerate(row)) + "</tr>"
            for row in sample["rows"]]
    page += "".join(rows) + "</tbody></table>\nPage generated: 24 December 2026 00:25:00\n</html>"

    def run(*args, code=0, data=page, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
            assert cli.main(["--json", *args]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    meta = run()["meta"]
    assert meta["total_parsed"] == meta["returned"] == 3 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] == "2026-04-27" and meta["page_generated"] == "2026-12-24T00:25:00+09:30"
    a, b = run("--road", "EXAMPLE road/test")["results"]
    assert a["speed_limit_kmh"] == 70 and b["published_status"] == "Pending"
    c, = run("--id", "4567")["results"]
    assert c["speed_limit_kmh"] is None and c["speed_limit_text"] == "Red light only"
    assert run("--id", "4567", data=page.replace("Operational", ""))["results"][0]["published_status"] is None
    assert run("--id", "8888")["meta"]["match"] == run("--road", "Unknown")["meta"]["match"] == "no match"
    damaged = page.replace("Operational", "Operati\ufffdnal", 1)
    bad = run(data=damaged)
    assert bad["meta"]["partial"] and bad["meta"]["returned"] == 2
    assert bad["meta"]["skipped"] == ["Example Road/Test Street (1234)"]
    assert run("--id", "1234", data=damaged)["meta"]["match"] == "unknown"
    run(code=6, data=page.replace("Fixed camera", "Fixed cam\ufffdra"))
    removed = page.replace(rows[0], "<!--" + rows[0] + "-->")
    m = run("--id", "1234", data=removed)["meta"]
    assert m["match"] == "no match" and m["total_parsed"] == 2 and not m["partial"]
    duplicate = run(data=page.replace("1234", "1235"))["meta"]
    assert duplicate["skipped_count"] == 2 and duplicate["total_parsed"] == 1
    assert all("1235" in label for label in duplicate["skipped"])
    for replacement in [rows[0].replace("<tr>", "<tr hidden>"), rows[0].replace("70km/h", "missing"),
                        rows[0].replace('headers="c3"', 'headers="c0"')]:
        bad = page.replace(rows[0], replacement)
        m = run("--id", "1234", data=bad)["meta"]
        assert m["partial"] and m["total_parsed"] == 2 and m["skipped_count"] == 1 and m["match"] == "unknown"
        assert "1234" in m["skipped"][0]
    for args in [("--road", " /"), ("--id", "A"), ("--road", "Example", "--id", "1234")]:
        run(*args, code=2)
    for bad in ("", page[:-8], page.replace("24 December", "10 December"), page.replace("2026-04", "2027-04"),
                page.replace("Speed limit", "New"), page.replace("</tr>", "", 2),
                page.replace("</html>", '<a rel="next">More</a></html>')):
        run(code=6, data=bad)
    run(code=4, error=cli.nzfetch.Blocked("403"))
    run(code=5, error=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(road=None, id=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["results"]
        print("[PASS]", len(data["results"]), "cameras", data["meta"]["latest_data"], data["meta"]["skipped"])
