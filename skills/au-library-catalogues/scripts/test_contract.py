#!/usr/bin/env python3
"""Run the CLI audit and offline HTML checks."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_results():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    page = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    query = "zzqvnbkxzy"
    alert = next(line for line in page.splitlines() if 'role="alert"' in line)
    base = "https://monlib.spydus.com/cgi-bin/spydus.exe/ENQ/OPAC/BIBENQ"
    params = "?ENTRY_TYPE=K&ENTRY_NAME=BS&SORTS=SQL_REL_BIB&ENTRY=" + query
    for final in (base, base + params.replace(query, "moon"), base + params + "&ENTRY=moon"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
            assert smoke_test.run(query)[0] == 6
    # Older result pages carry the exact miss message without a count script.
    with patch.object(cli, "fetch_text", return_value=page.replace("var searchCount = 0;", "")):
        assert smoke_test.run(query)[0] == 0
    with patch.object(cli, "fetch_text", return_value=page.replace(query, "Ma\u0304ori")):
        assert smoke_test.run("Māori")[0] == 0
        assert smoke_test.run("Maori")[0] == 6
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                page.encode(), "text/html", base + params)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--library", "monash", "--keywords", query, *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No records listed" in out.getvalue()
    with patch.object(cli, "fetch_text", return_value=page.replace(query, "unavailable")):
        assert smoke_test.run("unavailable")[0] == 0
    for bad in (page.replace("</main>", "Failed to load results</main>"),
                page.replace("</main>", "Maintenance</main>"), page.replace("<main>", "<link rel='next'><main>"),
                page.replace("<main>", "<!--<main>").replace("</main>", "</main>-->"),
                page.replace(query, "sun"), page.replace("searchCount = 0", "searchCount = 1"),
                page.replace("searchCount = 0", "searchCount = null"), page.replace(alert, "<!--" + alert + "-->"),
                page.replace("</main>", "<a rel='next'>Next</a></main>")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert smoke_test.run(query)[0] == 6


def check_keyword_records():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    from urllib.parse import parse_qs, urlsplit
    page = (Path(__file__).parents[1] / "tests/fixtures/search.html").read_text()
    for words, sent in (("1984", "1984"), ("Spider–Man", "Spider-Man"),
                        ("Ma\u0304ori O’Brien", "Māori O'Brien")):
        with patch.object(cli, "fetch_text", return_value=page.replace("moon", sent)):
            code, result = smoke_test.run(words)
            assert code == 0, result
            assert parse_qs(urlsplit(result["meta"]["source_url"]).query)["ENTRY"] == [sent]
    reserved = ('<span class="availability-text">Reserved: </span>'
                '<span class="availability-val">3</span>')
    with patch.object(cli, "fetch_text", return_value=page.replace("</fieldset>", reserved + "</fieldset>", 1)):
        first, second = smoke_test.run()[1]["results"]
        assert first["reserved"] == 3 and second["reserved"] is None
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--library", "monash", "--keywords", "moon"]) == 0
        assert out.getvalue().count("| reserved 3") == 1
    wrapped = reserved.replace(">3<", ">\n3\n<").replace("Reserved:", "\nReserved:")
    with patch.object(cli, "fetch_text", return_value=page.replace("</fieldset>", wrapped + "</fieldset>", 1)):
        assert smoke_test.run()[1]["results"][0]["reserved"] == 3
    for bad in (page.replace("Showing 1 - 2", "Showing 11 - 12"),
                page.replace("</html>", '<div class="alert alert-danger">Failed to load results</div></html>'),
                page.replace('<fieldset class="card card-list">', '<!--<fieldset class="card card-list">', 1)
                    .replace("</fieldset>", "</fieldset>-->", 1)):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert smoke_test.run()[0] == 6
    with patch.object(cli, "fetch_text", return_value=page.replace(">0<", ">9<")):
        code, result = smoke_test.run()
        assert code == 0 and result["results"][0]["position"] == 2
        meta = result["meta"]
        assert meta["skipped_count"] == 1 and "Moon & tide" in meta["skipped"][0]
        assert meta["partial"] and meta["returned"] == 1 and meta["total"] == 3
    with patch.object(cli, "fetch_text", return_value=page.replace("recdetails", "changed")):
        assert smoke_test.run()[0] == 6
    last_page = page.replace("of 3", "of 2").replace("Count = 3", "Count = 2")
    with patch.object(cli, "fetch_text", return_value=last_page.replace("record 2:", "record 1:")):
        meta = smoke_test.run()[1]["meta"]
        assert meta["paging_finished"] and meta["partial"] and meta["skipped_count"] == 1


if __name__ == "__main__":
    check_keyword_records()
    check_empty_results()
    report = audit_skill(Path(__file__).resolve().parents[1])
    smoke_test.fixtures()
    report["checks"].append("catalogue_search")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
