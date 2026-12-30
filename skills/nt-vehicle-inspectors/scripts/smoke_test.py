#!/usr/bin/env python3
"""Check directory parsing offline and read the complete register once."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    legend = "<br />".join(f"{letter}&nbsp;- Test {letter}" for letter in "ABCDEFGV")
    blocks = "".join(f'<h2><a>{area}</a></h2>{data["table"]}' for area in cli.AREAS)
    page = (f'<meta name="dcterms.modified" content="{data["modified"]}"/>\n<!--\n  Page generated: {data["generated"]}\n-->'
            '<h1>Find an authorised vehicle inspector</h1><h2>Where to book</h2>'
            f'<p>The following are the vehicle categories:</p><p>{legend}</p>{blocks}<h2>Contact</h2></html>')

    def run(code, *flags, source=page, error=None, final=cli.URL):
        reply = (source.encode(), "text/html", final)
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, 23, 30, tzinfo=cli.NT)
            assert cli.main([*flags, "--json"]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    full = run(0, final=cli.URL + "/")
    run(6, "--search", "missing", final=cli.URL + "/archive")
    sample = page.replace("Example A", "N.T. Paddy’s")
    for query in ("NT  Paddys", "Paddy's"):
        assert run(0, "--search", query, source=sample)["results"][0]["business"].startswith("N.T. Paddy’s")
    run(2, "--search", "...")
    assert len(full["results"]) == full["meta"]["total"] == 3 * len(cli.AREAS)
    assert full["meta"]["page_generated"].endswith("+09:30") and full["meta"]["latest_data"] == "2023-12-19"
    first, = run(0, "--area", "katherine", "--category", "f")["results"]
    assert first["business"] == "Example A & B" and first["categories"] == list("ACDEFV")
    assert run(0, "--category", "B", "--search", "road")["results"][0]["categories"] == list("ABCEV")
    assert run(0, "--category", "G")["meta"]["returned"] == len(cli.AREAS)
    for flags in (["--area", "missing"], ["--category", "H"], ["--search", " "], ["--search", "missing"]):
        run(2, *flags)
    for phone in ("", "TBC"):
        partial = run(0, source=page.replace("0000 000 000", phone, 1))
        assert partial["results"][0]["phone"] is None and "Alice Springs" in str(partial["warnings"])
    other = run(0, "--area", "Darwin", source=page.replace(";F;", ";X;", 1))
    assert other["meta"]["skipped"] == 1 and len(other["results"]) == 3
    for before, after in (("Business name", "Price"), ("</tr><tr>", "<tr>"),
                          ("</html>", ""), ("Darwin", "Other"),
                          ("<tbody>", "<tbody><tr>"), ("<table>", '<a rel="next"><table>')):
        run(6, source=page.replace(before, after, 1))
    run(6, source="")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    return run(0, source=page.replace("23 December", "15 December"))


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(area=None, category=None, search=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["meta"]["total"] - data["meta"].get("skipped", 0) == len(data["results"]) > 0
        print("[PASS]", len(data["results"]), "directory entries", data["meta"]["page_generated"])
