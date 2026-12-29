#!/usr/bin/env python3
"""Check ACT restrictions, context and live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def table(headers, records):
    head = "".join(f"<th>{cell}</th>" for cell in headers)
    rows = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in records)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


def fixture_page():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    protected, comparison, recreational, pests = json.loads(sample.read_text())
    item = "<li>Sample</li>"
    bodies = ["Catch-and-Release Zone" + item * 12, "closed season" + item * 17,
              "Prohibited" + item * 5, "NSW",
              "illegal " + table(["Species", "Description"], protected)
              + table(["Species", "Status", "Description"], comparison),
              "Examples " + table(cli.LIMITS, recreational), "Pests " + table(cli.LIMITS, pests),
              "enclosed traps prohibited"]
    source = ("<h1>Recreational fishing in the ACT</h1><h2>Where you can and can't fish in the ACT</h2>"
              '<a href="https://www.act.gov.au/__data/assets/image/map.jpg">Map</a>')
    for i, (name, body) in enumerate(zip(cli.SECTIONS, bodies)):
        if i == 4:
            source += "<h2>Species found in the ACT</h2>"
        source += f'<h3 class="act-h5">{name}</h3>{body}'
    source += ("<h2>General rules and regulations</h2>illegal<h2>Ethical fishing practices</h2>"
               "Last updated: 29 June 2026</html>")
    return source, recreational, item


def fixtures():
    source, recreational, item = fixture_page()
    with patch.object(cli, "fetch_text") as fetch:
        assert run(" ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = source
        code, data = run("cod")
        assert not code and data["meta"]["total"] == 13 and data["meta"]["returned"] == 2
        assert data["meta"]["latest_data"] == "2026-06-29"
        first, second = data["results"]
        assert first["category"] == "Protected species" and "daily_limit" not in first
        assert "Catch-and-Release Zone" in second["daily_limit"] and second["size"] == "55 cm to 75 cm"
        assert "September" in data["meta"]["rules"]["Cod comparison"]
        assert "prohibited" in run("yabby")[1]["meta"]["rules"]["Yabbies"]
        assert run("unlisted")[0] == 2
        fetch.return_value = source.replace("2026", "2016")
        assert "stale" in run()[1]["meta"]["warning"]
        for field in recreational[0][1:]:
            fetch.return_value = source.replace(field, "", 1)
            code, partial = run("yabby")
            assert not code and "Golden Perch" in str(partial["warnings"])
            assert run("Golden Perch")[0] == 6
            assert len(run()[1]["results"]) == 12
        for bad in ("", '<a rel = "next" href="?page=2">More</a>' + source, source[:-10],
                    source.replace("2026", "2099"), source.replace("closed season", "<del>closed season</del>"),
                    source.replace("Size", "Title"),
                    source.replace("<tr>", '<tr rowspan="2">', 1), source.replace("Carp", "Redfin"),
                    source.replace("closed season", ""), source.replace(item, "", 1),
                    source.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run("cod")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("cod")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("cod")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("cod")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture fish, water rules and errors")
    code, data = run("cod")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == 2 and data["meta"]["map_url"]
    print("[PASS] live ACT guide", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
