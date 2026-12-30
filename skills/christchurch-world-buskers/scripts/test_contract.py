#!/usr/bin/env python3
"""Offline repository and World Buskers Festival contracts."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import json
import sys
from pathlib import Path

from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def guide_and_partial(sample):
    day = "2027-01-21"
    item = sample[sample.index("<li "):sample.index("</li>") + 5]
    guide = ('<article class="timetable-card timetable-card--ticketed">'
             '<a href="' + cli.SITE + 'performance/festival-gala/" '
             'class="timetable-card__title timetable-stretched">Festival Gala</a>'
             '<span class="timetable-card__type">Ticketed &#8211; Book now</span>'
             '<a href="' + cli.SITE + 'venue/isaac-theatre-royal/" class="timetable-venue">Theatre</a></article>')
    free = guide.replace("Ticketed &#8211; Book now", "Busker/Free").replace(" timetable-card--ticketed", "")
    with patch.object(cli, "fetch_page") as fetch:
        for cards, expected in (("", None), (free, "Busker/Free"), (guide, "Ticketed"), (guide + free, None),
                                (free.replace("isaac-theatre-royal", "other-venue") + guide, "Ticketed")):
            fetch.return_value = sample.replace("<ul ", cards + "<ul ")
            assert run(day)[1]["results"][0]["show_type"] == expected
        timed = guide.replace('<span class="timetable-card__type">',
                              '<span class="timetable-card__time">6.30 pm</span><span class="timetable-card__type">')
        button = '<button aria-label="Save Festival Gala, Thursday 21 January 6.30 pm to my programme"></button>'
        untimed = free.replace("</article>", button + "</article>")
        for timing, expected in ((timed, None), (timed.replace("6.30 pm", "7.30 pm"), "Ticketed"),
                                 (untimed, None), (untimed.replace("6.30 pm", "7.30 pm"), "Busker/Free")):
            fetch.return_value = sample.replace("<ul ", timing + "<ul ")
            assert run(day)[1]["results"][0]["show_type"] == expected
        bad = item.replace("Festival Gala", "Odd &amp; Late").replace("7.30 pm", "9.30 pm")
        fetch.return_value = sample.replace(item, bad + item).replace("1 show", "2 shows").replace(
            "1 performance matches", "2 performances match")
        code, result = run(day, "--show", "Gala")
        assert code == 0 and result["results"][0]["name"] == "Festival Gala"
        meta = result["meta"]
        assert meta["returned"] == 1 and meta["total"] == 2 and meta["skipped_count"] == 1
        assert "Odd & Late" in meta["skipped"][0] and "Odd & Late" in meta["warning"]
        assert run(day, "--show", "Odd")[0] == 6
        fetch.return_value = fetch.return_value.replace("<ul ", guide + "<ul ")
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([day]) == 0
        assert "1/2 performances" in output.getvalue() and "Ticketed" in output.getvalue()
        assert "Odd & Late" in output.getvalue()


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/day.html").read_text()
    guide_and_partial(sample)
    empty = (sample.split("<li ")[0] + sample.split("</li>")[1]).replace("1 show", "0 shows").replace(
        "1 performance matches", "0 performances match")
    url = cli.BASE + "?date=20270121"
    with patch.object(cli.nzfetch, "fetch_bytes") as get, redirect_stdout(io.StringIO()):
        args = ["2027-01-21", "--json"]
        get.return_value = sample.encode(), "text/html", url.replace("/?", "?")
        assert cli.main(args) == 0
        for bad in (sample.replace('value="20270121"', 'value="20270122"'),
                    sample.replace('class="timetable-day"', 'class="timetable-day" data-date="20270122"'),
                    sample.replace("<li ", "<!--<li ").replace("</li>", "</li>-->")):
            get.return_value = bad.encode(), "text/html", url
            assert cli.main(args) == 6
        for final in (cli.BASE, url + "&date=20270122", url.replace("21", "22"), cli.SITE + "?date=20270121"):
            get.return_value = sample.encode(), "text/html", final
            assert cli.main(args) == 6
        get.return_value = empty.encode(), "text/html", url
        for flags in (["--json"], []):
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([args[0], *flags]) == 0
            assert "No performances listed" in out.getvalue()
            if flags:
                assert json.loads(out.getvalue())["results"] == []
        for bad in (empty.replace("0 shows", "1 show"), empty.replace("</ul>", "Unavailable</ul>")):
            get.return_value = bad.encode(), "text/html", url
            assert cli.main(args) == 6
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
