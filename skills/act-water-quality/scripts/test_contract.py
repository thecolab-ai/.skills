#!/usr/bin/env python3
"""Check date provenance, contact columns and partial coverage offline."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture_checks():
    data = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    tables = [data["table"].format(group=g, n=i) for i, g in enumerate(data["groups"])]
    page = data["start"] + "".join(tables) + data["end"]
    for final, code in ((cli.URL + "/", 0), (cli.URL + "/maintenance", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
            assert cli.run([]).get("error", {}).get("code", 0) == code
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_page", return_value=page) as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        out = cli.run(["--json"])
        assert out["meta"]["latest_data"] == "2026-12-10" and out["meta"]["stale"]
        assert out["meta"]["total"] == len(out["results"]) == 7 and not out["meta"]["partial"]
        assert out["meta"]["retrieved_at"].endswith("Z")
        a, = cli.run(["--search", "ginninderra"])["results"]
        assert a["site"] == "Example 0 West" and a["stale"]
        assert a["labels"] == {"Primary contact (Swimming)": "Label A", "Secondary contact (Boating)": "Label B"}
        dog, = cli.run(["--search", "pond"])["results"]
        assert dog["source_date"] is None and dog["stale"] is None and dog["labels"] == {"Dog swimming": "Label C"}
        for query in ("", "Burley Griffin", "unknown"):
            assert cli.run(["--search", query])["error"]["code"] == 2
        fetch.return_value = page.replace("Example Pond", "Example Pond, Test Circuit")
        assert cli.run(["--search", "Example Pond Test Circuit"])["results"][0]["site"] == "Example Pond, Test Circuit"
        assert cli.run(["--search", ","])["results"][0]["site"] == "Example Pond, Test Circuit"
        park, link = data["park"], data["map"]
        fetch.return_value = page.replace("Example 0", f'<a href="{park}">Example 0</a>').replace('href="#"', f'href="{link}"', 1)
        first, second, *rest = cli.run([])["results"]
        assert first["site"] == "Example 0 West" and first["site_url"] == park
        assert first["map_url"] == link.replace("&amp;", "&") and second["map_url"] is None
        assert rest[-1]["site_url"] is None and rest[-1]["map_url"] is None
        linked = fetch.return_value
        fetch.return_value = linked.replace("<td>Label C</td>", "")
        with patch.object(cli.sys, "argv", ["cli.py"]), redirect_stdout(StringIO()) as out:
            assert cli.main() == 0
        assert "Skipped 1" in out.getvalue() and park in out.getvalue() and first["map_url"] in out.getvalue()
        fetch.return_value = linked.replace(park, "javascript:bad").replace(link, "https://example.invalid/maps/foo")
        first = cli.run([])["results"][0]
        assert first["site_url"] is None and first["map_url"] is None
        fetch.return_value = page.replace('href="#"', f'href="{data["short_map"]}"', 1)
        assert cli.run([])["results"][0]["map_url"] == data["short_map"]
        fetch.return_value = page.replace("Label B", "", 1)
        out = cli.run([])
        assert out["meta"]["partial"] and out["results"][0]["labels"]["Secondary contact (Boating)"] is None
        fetch.return_value = page.replace("<td>Label B</td>", "", 1)
        out = cli.run([])
        assert len(out["results"]) == 6 and out["meta"]["partial"]
        assert out["meta"]["skipped_count"] == 1 and out["meta"]["skipped"][0]["site"] == "Example 0 West"
        assert cli.run(["--search", "Example 0 West"])["error"]["code"] == 6
        fetch.return_value = page.replace("Label B", "<strong>Label B", 1)
        out = cli.run([])
        assert len(out["results"]) == 6 and out["meta"]["skipped_count"] == 1
        assert out["meta"]["skipped"][0]["site"] == "Example 0 West"
        assert cli.run(["--search", "Example 0 West"])["error"]["code"] == 6
        fetch.return_value = fetch.return_value.replace("Example 0", "Example &amp; Test")
        assert cli.run([])["meta"]["skipped"][0]["site"] == "Example & Test West"
        mixed = re.sub("<tr><td>.*?</tr>", "", page, count=1)
        fetch.return_value = mixed
        out = cli.run([])
        assert len(out["results"]) == 6 and out["meta"]["partial"]
        assert "Lake Ginninderra" in out["meta"]["notice"]
        assert cli.run(["--search", "Pāddys River"])["results"][0]["group"] == "Paddys River"
        lake = cli.run(["--search", "Lake Ginninderra"])
        assert "error" not in lake and lake["results"] == [] and "No sites listed for Lake Ginninderra" in lake["meta"]["notice"]
        empty = re.sub("<tr><td>.*?</tr>", "", page)
        fetch.return_value = empty
        reply = cli.run([])
        assert reply["results"] == [] and reply["meta"]["total"] == 0 and reply["meta"]["partial"]
        with patch("sys.argv", ["cli.py"]), redirect_stdout(StringIO()) as out:
            assert cli.main() == 0
        assert cli.URL in out.getvalue() and "No sites listed" in out.getvalue()
        for bad in (empty.replace("</html>", "Access denied</html>"),
                    "<!--" + empty + "-->",
                    page.replace("</tbody>", "<row><td>Lost</td></row></tbody>", 1),
                    mixed.replace("<table>", "Report unavailable<table>", 1),
                    mixed.replace("</tbody>", "<td>Lost</td></tbody>", 1),
                    page.replace("<tr><td>", "<row><td>").replace("</td></tr>", "</td></row>"),
                    page.replace("</html>", '<a rel="nofollow next" href="/more">More</a></html>'),
                    page.replace("</html>", '<a href="?page=2">2</a></html>'),
                    page + '<a rel="next">', page[:-10], page.replace(tables[2], ""), page.replace("Swimming", "Fishing"),
                    page.replace("10 December", "31 December"), page.replace("Last updated", "Last edited"), ""):
            fetch.return_value = bad
            assert cli.run([])["error"]["code"] == 6
        fetch.return_value = page.replace("10 December", "21 December")
        assert not cli.run([])["meta"]["stale"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
