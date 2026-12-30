#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import cli
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from fixture_checks import check_fixtures, run  # noqa: E402


def check_seasons():
    page = (Path(__file__).parents[1] / "tests/fixtures/results.html").read_text()
    page = page.replace("11 matching", "2 matching").replace("Page 2 of 2", "Page 1 of 1")
    page = page.replace('value="sample"', 'value="samples show"')
    page = page.replace('class="card__description">', 'class="card__description"><p>One &amp; two</p>')
    card = page[page.index("<article"):page.index("</article>") + len("</article>")]
    other = card.replace("Up &amp; Away", "Other Show").replace("/example/", "/other/")
    with patch.object(cli, "fetch_text") as fetch:
        run(" ’— ", expected=2)
        fetch.assert_not_called()
        complete = page.replace("</section>", other + "</section>")
        fetch.return_value = complete.replace('value="samples show"', 'value="Handel’s"')
        assert run("Handel’s")["meta"]["total"] == 2
        fetch.assert_called_once()
        empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
        fetch.side_effect = [empty.replace("zzzxqnomatch789", "Sāmple’s—Show"), complete]
        assert run("Sāmple’s—Show")["meta"]["source_url"].endswith("query=samples+show")
        fetch.side_effect = None
        fetch.return_value = complete.replace("Other Show", "")
        data = run("samples show")
        assert len(data["results"]) == 1 and "/other/" in data["meta"]["skipped"][0]
        fetch.return_value = complete.replace("</section>", '<a class="card__link"></a></section>')
        run("samples show", expected=6)
        for bad in (other.replace("card__link", "missing"), other.replace("card__location", "other"),
                    other.replace("card --season", "other"), other.replace("/other/", "/example/")):
            fetch.return_value = page.replace("</section>", bad + "</section>")
            data = run("samples show")
            assert fetch.call_args.args[0].endswith("query=samples+show")
            row, = data["results"]
            assert row["description"] == "One & two" and row["title"] == "Up & Away"
            meta = data["meta"]
            assert meta["returned"] == meta["skipped_count"] == 1 and meta["total"] == 2
            assert not meta["paging_complete"] and "Other Show" in meta["skipped"][0]
            assert "Skipped 1" in meta["warning"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["samples show"]) == 0
        assert "One & two" in out.getvalue() and "Other Show" in out.getvalue()
        fetch.return_value = page.replace("</section>", other + "</section>").replace("card__location", "new")
        run("samples show", expected=6)


def main() -> int:
    check_seasons()
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    query = "zzzxqnomatch789"
    # The live redirect removes the slash before the query.
    final = cli.URL.rstrip("/") + "?query=" + query
    for flags in (["--json"], []):
        args = [query] + flags
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No listings found" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    # QPAC promotes other shows before the search area, even on an empty page.
    promoted = '<section id="justannounced"><article class="card --season"></article></section>'
    assert cli.parse(empty.replace("<input", promoted + "<input"), query, 1) == (0, 1, [])
    for keyword in ("rel=next", "search-results__page"):
        assert cli.parse(empty.replace(query, keyword), keyword, 1) == (0, 1, [])
    for extra in ("Unavailable", "<a rel='next'>Next</a>"):
        with patch.object(cli, "fetch_text", return_value=empty.replace("</section>", extra + "</section>")), redirect_stdout(io.StringIO()):
            assert cli.main([query, "--json"]) == 6
    for extra in ('<div class="search-results__page">Page 1 of 3</div>',
                  '<a rel=next href="?page=2">More</a>', '<article class="card --season"></article>'):
        with patch.object(cli, "fetch_text", return_value=empty.replace("</html>", extra + "</html>")), redirect_stdout(io.StringIO()):
            assert cli.main([query, "--json"]) == 6
    commented = empty.replace("<section", "<!--<section").replace("</section>", "</section>-->")
    with patch.object(cli, "fetch_text", return_value=commented), redirect_stdout(io.StringIO()):
        assert cli.main([query, "--json"]) == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()):
        assert cli.main([query, "--json"]) == 6
    page = (Path(__file__).parents[1] / "tests/fixtures/results.html").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get, redirect_stdout(io.StringIO()):
        get.return_value = page, "text/html", cli.URL.rstrip("/") + "?page=2&query=sample"
        assert cli.main(["sample", "--page", "2", "--json"]) == 0
        more = page.replace(b"</section>", b"<a rel='next' href='?page=3'>Next</a></section>")
        get.return_value = more, "text/html", cli.URL.rstrip("/") + "?page=2&query=sample"
        assert cli.main(["sample", "--page", "2", "--json"]) == 6
        get.return_value = page, "text/html", cli.URL + "?query=sample"
        assert cli.main(["sample", "--page", "2", "--json"]) == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_fixtures()
        result["checks"].extend(("provenance", "json_errors", "season_cards", "pagination"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
