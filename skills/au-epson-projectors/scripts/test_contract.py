#!/usr/bin/env python3
"""Check filters, incomplete cards, stock, price and repeated projector models offline."""
from unittest.mock import patch
import io
from contextlib import redirect_stdout
import json
import sys

import cli
from smoke_test import ROOT, PAGE, fixture_checks, run
from contract_test import audit_skill


def checks():
    fixture_checks()
    for rel in ("nofollow next", "prev"):
        run(page=PAGE.replace("</html>", f'<a rel="{rel}" href="?page=2">More</a></html>'), expected=6)
    for model in ("“CŌ–FH02”", "co fh02", "CO‑FH02", "v11ha85053"):
        assert run(model)["results"] == run("CO-FH02")["results"]
    run("’", expected=2)
    run("CO-FH02-", expected=2)
    distinct = PAGE.replace("CO-W01", "CO--FH02")
    assert [r["model"] for r in run("CO--FH02", page=distinct)["results"]] == ["CO--FH02"]
    assert [r["model"] for r in run("CO-FH02", page=distinct)["results"]] == ["CO-FH02"]
    empty = PAGE[:PAGE.index(cli.SLIDE)] + PAGE[PAGE.rindex("</ul>"):]
    run("CO-FH02", page=empty, expected=6)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch", return_value=empty), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(flags) == 0, out.getvalue()
        assert "No projectors listed for Home Theatre Projectors" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    assert run(page=empty)["meta"]["partial"]
    run(expected=6, page=empty.replace("<html>", "<html>Maintenance"))
    run(expected=6, page=empty.replace("<ul>", "<ul><li></li>"))
    run(expected=6, page=empty.replace("</ul>", "</ul></div>"))
    run(expected=6, page=empty.replace("</ul>", "Unavailable</ul>"))
    run(expected=6, page=PAGE.replace(cli.SLIDE, "<li>"))
    for model in ("", "NO-SUCH-PROJECTOR", "CO", "--page", "../"):
        run(model, expected=2)
    for page in ("", PAGE[:-12], PAGE + "<a rel='next'>", PAGE.replace("product-name", "title"),
                 PAGE.replace(cli.SLIDE, "<li>", 1), PAGE.replace("projectors-for-home", "other")):
        run(expected=6, page=page)
    for field in ("$1,149.00", "inc. GST", "Out of stock", "id=CO-FH02", "out-of-stock"):
        bad = PAGE.replace(field, "unknown")
        doc = run(page=bad)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_cards"] == [1]
        assert doc["meta"]["skipped_names"] == ["CO-FH02"]
        assert doc["results"][0]["model"] == "CO-W01"
        run("CO-FH02", page=bad, expected=6)
    damaged = [PAGE.replace("product-container", "item", 1)]
    for tag in ("del", "s", "strike"):
        for value in ("1,149.00", "$1,149.00"):
            damaged.append(PAGE.replace(value, f"<{tag}>{value}</{tag}>"))
    for page in damaged:
        data = run(page=page)
        assert data["meta"]["skipped_cards"] == [1] and data["meta"]["partial"]
        assert [r["model"] for r in data["results"]] == ["CO-W01"]
    repeated = PAGE[PAGE.index(cli.SLIDE):PAGE.index(cli.SLIDE, PAGE.index(cli.SLIDE) + 1)]
    heading = '<h2 class="mb-0">Gaming</h2>'
    group = '<section class="splide" aria-label="Gaming"><ul>' + repeated + "</ul></section>"
    both = PAGE.replace("</html>", heading + group + "</html>")
    mixed = both.replace(group, group.replace(repeated, ""))
    data = run(page=mixed)
    assert data["results"] == run()["results"] and data["meta"]["partial"]
    assert "Gaming" in data["meta"]["note"]
    run("UNKNOWN", expected=6, page=mixed)
    run(expected=6, page=mixed.replace("<ul></ul>", "<ul>Unavailable</ul>"))
    doc = run(page=both)
    assert doc["meta"]["total_cards"] == 3 and doc["meta"]["total"] == 2
    assert doc["results"][0]["categories"] == ["Home Theatre Projectors", "Gaming"]
    for label in ("<h2>Gaming</h2>", ""):
        cards = run(page=both.replace(heading, label))
        assert cards["results"] == doc["results"]
    missing = run(page=both.replace('aria-label="Gaming"', ""))
    assert missing["meta"]["skipped_cards"] == [3] and missing["meta"]["partial"]
    assert missing["meta"]["skipped_names"] == ["CO-FH02"]
    assert missing["results"][0]["categories"] == ["Home Theatre Projectors"]
    mismatch = run(page=both.replace("1,149.00", "1,499.00", 1))
    assert mismatch["meta"]["skipped_cards"] == [1, 3] and mismatch["meta"]["returned"] == 1
    assert mismatch["meta"]["skipped_names"] == ["CO-FH02", "CO-FH02"]
    with patch.object(cli, "fetch", return_value=bad), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "CO-FH02" in out.getvalue()
    run(expected=4, failure=cli.nzfetch.Blocked("403"))
    run(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    doc = run(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))
    assert doc["error"]["retry_after"] == "45"


def check_redirects():
    url = cli.URL
    page = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
