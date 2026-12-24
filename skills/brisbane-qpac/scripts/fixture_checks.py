"""Check single-page boundaries, missing dates and inaccessible sources."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def run(*args, expected=0):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
    if expected:
        assert payload["error"]["code"] == rc and payload["results"] == []
    return payload



def check_fixtures():
    page = (FIXTURES / "results.html").read_text()
    args = ("sample", "--page", "2")
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        data = run(*args)
        m = data["meta"]
        assert m["source_url"].endswith("/?query=sample&page=2")
        assert m["page"] == m["pages"] == 2 and m["total"] == 11 and m["returned"] == 1
        assert m["next_page"] is None and not m["paging_complete"] and m["latest_data"] is None
        row, = data["results"]
        assert row["title"] == "Up & Away" and row["kicker"] == "Example Company"
        assert row["when"] == "Until 4 Mar 2027" and row["venue"] == "Example Hall"
        assert row["accessibility_labels"] == ["Example access"]
        run("sample", expected=6)
        run("other", "--page", "2", expected=6)
        run("sample", "--page", "3", expected=2)
        run(" ", expected=2)
        run("--page", "0", expected=2)
        no_date = page.replace('<div class="card__date-range">Until 4 Mar 2027</div>', "")
        for bad in ("", page[:-10], page.replace("card__date-range", "other"), page.replace("11 matching", "12 matching"),
                    page.replace("card__location", "other"), page.replace("card__heading-base", "title"),
                    page.replace('title="Example access"', ''), page.replace("Until 4 Mar 2027", ""),
                    page.replace("Page 2 of 2", "Page 2 of 3"), page.replace("</article>", "")):
            fetch.return_value = bad
            run(*args, expected=6)
        undated = no_date.replace("Example Hall", "QPAC").replace("11 matching", "2 matching")
        undated = undated.replace("Page 2 of 2", "Page 1 of 1")
        card = undated[undated.index("<article"):undated.index("</article>") + len("</article>")]
        fetch.return_value = undated.replace("</section>", card.replace("/2027/", "/2026/") + "</section>")
        first, second = run("sample")["results"]
        assert first["when"] is second["when"] is None and first["venue"] == "QPAC"
        assert first["title"] == second["title"] and first["url"] != second["url"]
        single = no_date.replace("Example Hall", "Digital Stage").replace("11 matching results", "1 matching result")
        fetch.return_value = single.replace("Page 2 of 2", "Page 1 of 1")
        digital = run("sample")
        assert digital["meta"]["paging_complete"] and digital["results"][0]["when"] is None
        start = page.index('<div class="search-results__count">')
        fetch.return_value = (page[:start] + '<div class="search-results__no-results">No results found.</div>'
                              + page[page.index("</section>"):])
        run("sample", expected=2)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
