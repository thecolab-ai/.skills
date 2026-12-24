"""Offline article tests and a live index check."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args, page=None, detail=None, code=0):
    if page is None:
        page = (ROOT / "list.html").read_text(encoding="utf-8")
    if detail is None:
        detail = (ROOT / "detail.html").read_text(encoding="utf-8")
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page, detail]):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.INDEX and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    data = invoke()
    m, rows = data["meta"], data["results"]
    assert m["returned"] == m["total"] == len(rows) == 2 and not m["partial"] and m["paging_complete"]
    assert m["latest_data"] == "2026-12-19T09:00" and m["timezone"] == "Pacific/Auckland"
    assert rows[-1]["event_local"] == "2026-07-02T14:21"
    assert invoke("--search", "Gate Pa")["results"] == rows[:1]
    assert invoke("--date", "2026-07-02", "--search", "welcome")["results"] == rows[1:]
    assert invoke("--date", "2026-12-21")["meta"]["no_match"]
    assert invoke("--search", "missing")["meta"]["no_match"]
    record, = invoke("--id", "101")["results"]
    assert record["posted"] == "2026-12-21" and record["report"].endswith("unknown.")
    assert record["actions"] == "Sample action. Further checks planned."
    for args in (("--id", "100"), ("--id", "101", "--search", "test"), ("--id", "../"),
                 ("--date", "2026-02-29"), ("--search", " ")):
        invoke(*args, code=2)
    page = (ROOT / "list.html").read_text(encoding="utf-8")
    for bad in ("", page[:-14], page + page, page.replace("</html>", '<a rel="next"></a></html>'),
                page.replace("ArticleRepeat:After", "missing"), page.replace("EDN_simpleDate", "other")):
        invoke(page=bad, code=6)
    for old, new in (("19/12/2026", "19/12/2027"), ("19 December", "18 December"),
                     ("www.tauranga.govt.nz", "example.org"), ("Example Road", "�"),
                     ("<article ", "<article hidden "), ("Gate Pā", "<del>Gate Pā</del>")):
        partial = invoke(page=page.replace(old, new, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["card 1"]
        assert partial["results"] == rows[1:]
    before, first, last = page.split("<!--ArticleTemplate-->")
    empty = "<!--ArticleTemplate-->".join((before, " ", last))
    damaged = invoke(page=empty)
    assert damaged["results"] == rows[1:] and damaged["meta"]["skipped"] == ["card 1"]
    assert damaged["meta"]["total"] == 2 and damaged["meta"]["partial"]
    invoke(page=page.replace(first, first + first), code=6)
    invoke(page=page.replace("</html>", first + "</html>"), code=6)
    duplicate = page.replace("<!--ArticleRepeat:After:-->", "<!--ArticleTemplate-->" +
                             page.split("<!--ArticleTemplate-->")[1] + "<!--ArticleRepeat:After:-->")
    assert invoke(page=duplicate)["results"] == rows[1:]
    detail = (ROOT / "detail.html").read_text(encoding="utf-8")
    for bad in (detail.replace("101", "111"), detail.replace("9:00 am", "9:05 am"),
                detail.replace("Dec 21", "Dec 12"), detail.replace("Example Road", "Other Road"),
                detail.replace("<div>Posted:", "<div hidden>Posted:"),
                detail.replace('class="EDN_meta-details"', 'class="EDN_meta-details" hidden'),
                detail.replace("2026</strong>,", "2026</strong>, corrected to Dec 22, 2026"),
                detail.replace("<div>Posted:", "<div>Posted: <del>Dec 22, 2026</del>"),
                detail.replace("Further Information", "missing"), detail[:-10]):
        invoke("--id", "101", detail=bad, code=6)
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    invoke("--id", "101", detail=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="50"), code=4)
    assert limited["error"]["retry_after"] == "50"


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture dates, notices, actions, partial rows and errors")
    result = cli.lookup([])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert result["results"] and not result["meta"]["partial"], result.get("error")
        print("[PASS] live notices", len(result["results"]), result["meta"]["latest_data"])
