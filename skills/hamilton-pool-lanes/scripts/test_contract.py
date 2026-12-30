#!/usr/bin/env python3
"""Offline CLI contract and lane timetable tests."""
from pathlib import Path

from smoke_test import check_fixtures
from contract_test import run_contract_test


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import re
    import cli
    from smoke_test import SAMPLE
    # All 56 published Gallagher times are present, none at 00:01.
    full = SAMPLE.with_name("gallagher.html").read_text()
    with patch.object(cli, "fetch_page", return_value=full), \
            patch.object(cli, "now", return_value=cli.datetime(2026, 12, 27, 7, 30, tzinfo=cli.NZ)):
        assert len(cli.lookup(["gallagher"])["results"]) == 56
        result = cli.lookup(["gallagher", "--time", "00:01"])
        assert result["meta"]["no_match"] and not result["results"] and "error" not in result
    mixed = re.sub(r'&quot;Morning&quot;:\{[^}]+\}', '&quot;Morning&quot;:{}', SAMPLE.read_text())
    with patch.object(cli, "fetch_page", return_value=mixed), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["waterworld", "--date", "2026-07-01", "--json"]) == 0
        data = json.loads(out.getvalue())
        assert len(data["results"]) == 2 and data["meta"]["skipped"] == ["Sample Pool / Morning"]
    damaged = SAMPLE.read_text().replace("Sample Pool", "\ufffd")
    with patch.object(cli, "fetch_page", return_value=damaged):
        assert cli.lookup(["waterworld", "--date", "2026-07-01", "--pool", "Sample Pool"])["error"]["code"] == 6
    empty = re.sub(r':items="[^"]+"', ':items="{}"', SAMPLE.read_text())
    for reply in (empty, re.sub(r'&quot;:[{][^{}]+[}]', '&quot;:{}', SAMPLE.read_text())):
        with patch.object(cli, "fetch_page", return_value=reply):
            assert cli.lookup(["waterworld", "--date", "2026-07-01"])["error"]["code"] == 6
    from smoke_test import invoke
    invoke("<!--" + SAMPLE.read_text() + "-->", "--time", "20:30", code=6)
    invoke(mixed, "--time", "06:00", code=6)
    invoke(SAMPLE.read_text().replace("[1,0,2,2,1,1,3]", "[1]"), "--time", "20:30", code=6)


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase
    url = cli.BASE + "/5"
    equivalent = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in (cli.BASE, cli.BASE + "/6"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    check_empty()
    from smoke_test import SAMPLE, invoke
    late = invoke(SAMPLE.read_text(), hour=0, day=2)
    assert late["meta"]["date"] == "2026-07-02" and "Stale" in late["meta"]["note"]
    assert late["results"][0]["spaces_left"] == 0
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
