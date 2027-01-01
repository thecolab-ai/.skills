#!/usr/bin/env python3
"""Offline repository and SpeedwayHub contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import re
    import cli
    page = (Path(__file__).parents[1] / "tests/fixtures/upcoming.html").read_text()
    empty = re.sub("<article.*?</article>", "", page, flags=re.S).replace("-->3<!--", "-->0<!--")
    grid = empty.replace("</html>", '<section class="grid gap-6 md:grid-cols-2 lg:grid-cols-3"></section></html>')
    for bad in (empty, grid, grid.replace("</section>", "Unavailable</section>"), "<a rel='next'>" + grid,
                grid.replace("0<!--", "1<!--")):
        reply = bad.encode(), "text/html", cli.INDEX
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == 6


def check_cards():
    from datetime import datetime
    from unittest.mock import patch
    import cli
    from smoke_test import run

    page = (Path(__file__).parents[1] / "tests/fixtures/upcoming.html").read_text()
    chips = ('<a href="/classes" class="chip">Super Saloons</a>'
             '<a href="/classes">Stockcars</a><span>+<!-- -->4</span>')
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli, "datetime", wraps=datetime) as now:
        now.now.return_value = datetime(2026, 12, 26)
        fetch.return_value = page.encode(), "text/html", cli.INDEX
        assert run("--class", "Stockcars")[0] == 6
        nav = page.replace("</html>", '<a href="/news?page=2">News</a></html>')
        fetch.return_value = nav.encode(), "text/html", cli.INDEX
        assert run()[0] == 0
        for link in ("?page=2", "/page/2/", "/events?page=2"):
            paged = page.replace("</html>", f'<a href="{link}">Next</a></html>')
            fetch.return_value = paged.encode(), "text/html", cli.INDEX
            assert run()[0] == 6
        extra_link = page.replace("</html>", '<a href="/events/missing">more</a></html>')
        fetch.return_value = extra_link.encode(), "text/html", cli.INDEX
        assert run()[0] == 6
        fetch.return_value = page.replace("</article>", chips + "</article>", 1).encode(), "text/html", cli.INDEX
        code, data = run("--class", "“Sūper–Saloons”", "--place", "Stratford")
        assert code == 0 and not data["meta"]["partial"]
        row, = data["results"]
        assert row["class_preview"] == ["Super Saloons", "Stockcars"] and row["additional_class_count"] == 4
        code, missing = run("--class", "Saloons")
        assert code == 2 and "incomplete" in missing["error"]["message"]
        assert run("--class", "’")[0] == 2
        assert run("--class", "Stockcars", "--title", "Club")[0] == 2
        assert run()[1]["results"][1]["class_preview"] == []
        spaced = chips.replace("+<!-- -->4", "+ 4")
        fetch.return_value = page.replace("</article>", spaced + "</article>", 1).encode(), "text/html", cli.INDEX
        assert run("--class", "Stockcars")[1]["results"][0]["additional_class_count"] == 4
        damaged = spaced.replace("Stockcars", "Stock&#xfffd;cars")
        fetch.return_value = page.replace("</article>", damaged + "</article>", 1).encode(), "text/html", cli.INDEX
        assert run("--class", "Stockcars")[0] == 6
        fetch.return_value = page.replace("</article>", chips + "</article>", 1).encode(), "text/html", cli.INDEX
        # A preview on an excluded meeting cannot verify coverage of the upcoming list.
        now.now.return_value = datetime(2026, 12, 27)
        assert run("--class", "Stockcars")[0] == 6
        now.now.return_value = datetime(2026, 12, 26)
        for before, after in [("11:00 AM", "13:00 AM"), ("Sunday", "Monday"),
                              ("2027-01-03", "2027-02-31"), ("West Melton", "�"),
                              ('href="/events/club', 'href="/broken/club'),
                              ("West Melton</a>", 'West Melton</a><a href="/classes"></a>')]:
            source = page.replace(before, after, 1)
            fetch.return_value = source.encode(), "text/html", cli.INDEX
            code, data = run()
            meta = data["meta"]
            assert code == 0 and meta["partial"] and meta["listed"] == 3 and meta["returned"] == 2
            label = "Race Day" if before == "Sunday" else "Club Meeting"
            assert meta["skipped_count"] == 1 and label in meta["skipped"][0]
            code, missing = run("--title", label)
            assert code == 6 and missing["meta"]["skipped"] == meta["skipped"]
        duplicate = page.replace("</html>", page[page.index("<article>"):page.index("</article>")+10] + "</html>")
        fetch.return_value = duplicate.replace("-->3<!--", "-->4<!--").encode(), "text/html", cli.INDEX
        code, data = run()
        assert code == 0 and data["meta"]["skipped_count"] == 1 and data["meta"]["returned"] == 3


if __name__ == "__main__":
    check_cards()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
