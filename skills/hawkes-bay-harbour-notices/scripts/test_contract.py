#!/usr/bin/env python3
"""Offline news coverage, dates and errors."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/index.html").read_text(encoding="utf-8")


def invoke(page=PAGE, *args, final=cli.SOURCE_URL):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    assert fetch.call_count <= 1
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke()
    meta = data["meta"]
    assert code == 0 and meta["latest_data"] == "2026-12-23"
    assert meta["returned"] == meta["total"] == len(data["results"]) == 3 and meta["paging_complete"]
    assert data["results"][0]["published"] is None
    assert data["results"][0]["url"].startswith(cli.ROOT + "assets/")
    code, data = invoke(PAGE, "--title", "maori")
    assert code == 0 and data["meta"]["latest_data"] == "2026-11-02"
    assert len(data["results"]) == 1 and "/2067/" in data["results"][0]["url"]
    page = PAGE.split("<li>")[0] + PAGE.split("</li>")[1].split('<div id="article')[0] + "</div></html>"
    assert invoke(page)[0] == 6
    blank = page.replace('data-num-items="2"', 'data-num-items="0"')
    assert invoke(blank.replace("<button>", "Unavailable<button>"))[0] == 6
    assert invoke(blank)[0] == 6
    news = PAGE.split("<li>")[0] + PAGE.split("</li>")[1]
    code, data = invoke(news)
    assert code == 0 and len(data["results"]) == 2 and data["meta"]["partial"]
    assert "directions" in data["meta"]["note"] and invoke(news, "--title", "Māori")[0] == 0
    assert invoke(news, "--title", "Nelson")[0] == 6
    assert invoke(news.replace("</ul>", "Unavailable</ul>"))[0] == 6
    assert invoke(news.replace("</html>", "<link rel = next href='/more'></html>"))[0] == 6
    directions = PAGE.split('<div id="article')[0] + "</div></html>"
    directions = directions.replace('data-num-items="2"', 'data-num-items="0"')
    code, data = invoke(directions)
    assert code == 0 and len(data["results"]) == 1 and data["meta"]["partial"]
    assert "news" in data["meta"]["note"] and invoke(directions, "--title", "Clive")[0] == 6
    assert invoke(directions.replace("<button>", "Unavailable<button>"))[0] == 6
    for bad in ("", PAGE[:-12], PAGE.replace('data-num-items="2"', 'data-num-items="1"'),
                PAGE.replace("<html>", '<a rel="next">Next</a>')):
        assert invoke(bad, "--title", "Nelson")[0] == 6
    for term in ("Harbourmaster directions", "newsitem", "article2067"):
        assert invoke(PAGE.replace(term, "", 1))[0] == 6, term
    for old, new, name in (("December 2026", "December 2027", "Clive River"),
                           ("article/2067/", "article/2084/", "Iron Māori"),
                           ("2067", "2084", "Iron Māori"),
                           ("datestamp", "", "Clive River"), (".pdf", ".htm", "Nelson Wharf")):
        damaged = PAGE.replace(old, new, 1) if old == "datestamp" else PAGE.replace(old, new)
        code, data = invoke(damaged)
        assert not code and len(data["results"]) == 2 and data["meta"]["partial"]
        assert data["meta"]["skipped"] == 1 and name in data["meta"]["skipped_entries"][0]
        assert name in data["meta"]["note"]
        assert invoke(damaged, "--title", name)[0] == 6
    assert invoke(PAGE.replace("datestamp", "changed"))[0] == 6
    mismatch = PAGE.replace("Clive River", "Other title", 1)
    assert invoke(mismatch, "--title", "Nelson")[1]["meta"]["skipped"] == 1
    assert invoke(mismatch, "--title", "Clive")[0] == 6
    assert invoke(PAGE, final=cli.ROOT)[0] == 6
    excerpt = "Te Awa o Mokotūāraro – New Year’s..."
    page = PAGE.replace("<p>...</p>", f"<p>{excerpt}</p>", 1)
    assert invoke(page, "--title", "Mokotuararo")[0] == 2
    code, data = invoke(page, "--search", "Mokotuararo-New Years")
    assert code == 0 and data["results"][0]["summary"] == excerpt and len(data["results"]) == 1
    assert invoke(page, "--search", "01/26 - Nelson")[0] == 0
    assert invoke(page, "--search", " ’ ")[0] == 2
    assert invoke(page, "--search", "Clive", "--title", "Nelson")[0] == 2
    hidden = "<script>unusedtext</script><style>.unusedtext{}</style><!-- unusedtext -->"
    marked = page.replace(excerpt, hidden + excerpt)
    assert invoke(marked, "--search", "unusedtext")[0] == 2
    assert invoke(marked, "--search", "Mokotūāraro")[1]["results"][0]["summary"] == excerpt
    for term in ("  ", "unknown"):
        assert invoke(PAGE, "--title", term)[0] == 2
    assert invoke(PAGE, "--page", "2")[0] == 2
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    import cli
    from nztime import NZ
    assert cli.NZ is NZ
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
