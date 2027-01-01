#!/usr/bin/env python3
"""Check page boundaries, dates, links and network failures offline."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/listing.html").read_text(encoding="utf-8")
SECOND = PAGE.replace("1 - 3 of 3", "21 - 23 of 23").replace("</html>", """
<div class="pagination clear">
<li class="prev"><a class="prev paginate-left" href="/resources-and-learning/case-notes-and-court-decisions/?start=0">&lt;</a></li>
<li class="active"><a class="disabled">2</a></li>
<li class="next disabled"><a class="next paginate-right disabled">&gt;</a></li>
</div></html>""")


def check(*args, page=PAGE, code=0, final=None):
    output = io.StringIO()

    def fetch(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", url if final is None else final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(output):
        assert cli.main(["notes", *args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    out = check()
    assert out["meta"]["paging_complete"] and out["meta"]["latest_data"] == "2026-08-21"
    assert out["results"][-1]["listed"] is None
    row, = check("--contains", "PRINCIPLE 6")["results"]
    assert row["title"].startswith("Case Note 329928") and row["url"].endswith("-held-by-employer/")
    meta = check("--page", "2", "--contains", "329275", page=SECOND)["meta"]
    assert meta["partial"] and not meta["paging_complete"] and meta["next_page"] is None
    assert meta["total"] == 23 and meta["page_count"] == 3 and meta["returned"] == 1
    assert meta["source_url"].endswith("?start=20")


def odd_cards():
    # Two distinct case titles cannot both be verified from one record link.
    links = re.findall(r'<h4><a href="([^"]+)"', PAGE)
    conflict = PAGE.replace(links[1], links[0])
    out = check(page=conflict)
    assert out["meta"]["skipped_count"] == 2 and out["meta"]["returned"] == 1
    assert "24242" in out["results"][0]["title"]
    check("--contains", "329928", page=conflict, code=6)
    for old, new, label in (("2026-08-21", "2999-08-21", "329928"), ("21 August", "22 August", "329928"),
                            ('datetime=""', 'datetime="2025-01-01 09:00:00"', "24242"),
                            ('href="/resources', 'href="/elsewhere', "329928"),
                            ("<p>A woman", "<aside>A woman", "329928")):
        broken = PAGE.replace(old, new, 1)
        out = check(page=broken)
        meta = out["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and label in meta["skipped"][0]
        assert meta["page_count"] == 3 and meta["returned"] == 2 and meta["total"] == 3
        assert all(label not in r["title"] for r in out["results"])
        assert check("--contains", label, page=broken, code=6)["meta"]["skipped"] == meta["skipped"]
    assert check(page=broken)["meta"]["latest_data"] == "2025-06-27"
    url = cli.BASE + cli.section_path("notes")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "", url)), \
            redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
        assert cli.main(["notes"]) == 0
        assert "Skipped 1" in err.getvalue() and "329928" in err.getvalue()


def hostile():
    for args in (["--page", "0"], ["--contains", ""], ["--contains", "unmatched"]):
        check(*args, code=2)
    for page in ("", PAGE[:-10],
                 PAGE.replace("Case notes", "Court decisions"), PAGE.replace("1 - 3", "1 - 2"),
                 PAGE.replace("/resources-and-learning/", "https://other.invalid/"),
                 PAGE.replace("<h4>", "<h3>"), SECOND):
        check(page=page, code=6)
    check("--page", "2", page=SECOND.replace("start=0", "start=40"), code=6)
    check(page=cli.nzfetch.Blocked("403"), code=4)
    check(page=cli.nzfetch.FetchError("timeout"), code=5)
    err = check(page=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert err["error"]["retry_after"] == "45"


def check_empty():
    empty = PAGE.split("<article")[0].replace("1 - 3 of 3", "0 - 0 of 0") + "</html>"
    assert check(page=empty)["results"] == []
    reply = (empty.encode(), "text/html", cli.BASE + cli.section_path("notes"))
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["notes"]) == 0 and "No entries listed" in out.getvalue()
    for extra in ("<a rel='next'>More</a>", "Unable to load", "<a href='?start=20'>2</a>"):
        check(page=empty.replace("</html>", extra + "</html>"), code=6)
    check("--page", "2", page=SECOND.replace("</html>", "<a rel='next'>More</a></html>"), code=6)
    check(page=PAGE.replace("<article", "<template><article").replace("</article>", "</article></template>"), code=6)
    check(page=PAGE.replace("1 - 3 of 3", "0 - 0 of 0"), code=6)
    check("--page", "2", page=SECOND, final=cli.BASE + cli.section_path("notes"), code=6)
    check(page=PAGE, final=cli.BASE + cli.section_path("court"), code=6)


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    fixtures()
    odd_cards()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
