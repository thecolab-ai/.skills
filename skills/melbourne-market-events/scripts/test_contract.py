#!/usr/bin/env python3
"""Check the offline event fixtures and CLI contract."""
from pathlib import Path
import sys
import json

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test


def check_empty():
    import re
    from unittest.mock import patch
    import cli
    from smoke_test import reply

    page = (Path(__file__).parents[1] / "tests/fixtures/events.html").read_text()
    empty = re.sub(r"<article.*?</article>", "", page, flags=re.S).replace("2 events", "0 events")
    from contextlib import redirect_stdout
    from io import StringIO

    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(empty)), redirect_stdout(StringIO()) as out:
            assert cli.main(flags) == 0
        assert "No events listed" in out.getvalue()
        if flags:
            assert json.loads(out.getvalue())["results"] == []
    for bad in (empty.replace("</span>", "</span>Unavailable"), empty.replace("0 events", "1 event", 1),
                page.replace("article", "div").replace("2 events", "0 events")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(bad)):
            assert cli.lookup([])["error"]["code"] == 6


def check_categories():
    import cli
    from contextlib import redirect_stdout
    from datetime import date
    from io import StringIO
    from unittest.mock import patch

    page = (Path(__file__).parents[1] / "tests/fixtures/events.html").read_text()
    tags = ('<ul class="whats-on-card__tags">'
            '<li><a class="whats-on-tag" href="https://qvm.com.au/whats-on-category/kids-family/">'
            'Kids &amp; Family</a></li>'
            '<li><a class="whats-on-tag" href="https://qvm.com.au/whats-on-category/music/">Music</a></li></ul>')
    page = page.replace('<article ', '<article data-types="music kids-family" ', 1)
    page = page.replace('<h3 ', tags + '<h3 ', 1)
    today = date(2026, 12, 24)
    first, second = cli.parse(page, today)["results"]
    assert first["categories"] == ["Kids & Family", "Music"]
    assert second["categories"] is None
    extra = '<li><a href="https://qvm.com.au/whats-on-category/foodie/">Foodie</a></li>'
    for bad in (page.replace("</ul>", extra + "</ul>", 1),
                page.replace("music kids-family", "foodie"), page.replace(">Music<", "> <"),
                page.replace(tags, ""), page.replace(tags, tags * 2)):
        data = cli.parse(bad, today)
        assert data["results"][0]["categories"] is None and data["meta"]["returned"] == 2
        assert "categories" in data["meta"]["warning"]
    partial = cli.parse(page.replace("$12", "$"), today)
    assert partial["meta"]["skipped_titles"] == ["Demo"]
    assert partial["meta"]["skipped"] == ["Upcoming event 2"]
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0
    assert "Kids & Family, Music" in out.getvalue() and "Upcoming event 2 Demo" in out.getvalue()


if __name__ == "__main__":
    check_categories()
    check_empty()
    fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
