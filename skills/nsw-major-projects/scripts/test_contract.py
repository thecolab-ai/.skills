#!/usr/bin/env python3
"""Offline NSW project identity, pagination and date checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "listing.html").read_text()
DETAIL = (FIX / "project.html").read_text()


def run(*args, responses=None, code=0, today="2026-12-23", redirects=None):
    replies = iter(responses or [PAGE, DETAIL])

    def fetch(url, **kwargs):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", (redirects or {}).get(url, url)

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        clock.now.return_value = datetime.fromisoformat(today)
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def variant(page, n):
    return page.replace("97158458", str(n)).replace("bombo-quarry", f"site-{n}")


def fixtures():
    result = run()
    row, = result["results"]
    assert row["council"] == "Kiama Municipality" and row["number"] == "SSD-97158458"
    assert row["location"] is row["development_type"] is row["main_project_number"] is None
    assert row["start_date"] == "2026-12-17" and row["end_date"] == "2027-02-05"
    assert result["meta"]["paging_complete"] and result["meta"]["next_offset"] is None
    winter = DETAIL.replace("2026-12-16T13", "2026-06-16T14").replace("17/12", "17/06")
    assert run(responses=[PAGE, winter], today="2026-06-17")["results"][0]["start_date"] == "2026-06-17"
    header, card = PAGE.replace("1 result", "10 results").split('<div class="card ">')
    card = '<div class="card ">' + card.split("</html>")[0]
    first = header + "".join(variant(card, i) for i in range(9)) + (
        '<li aria-current="page">1</li><li class="pager__next">'
        '<a href="?status=Exhibition&amp;page=1">Next</a></li></html>')
    last = header + variant(card, 9) + '<li aria-current="page">2</li></html>'
    page = run("--offset", "8", responses=[first, last, variant(DETAIL, 8), variant(DETAIL, 9)])
    assert [r["number"] for r in page["results"]] == ["SSD-8", "SSD-9"]
    assert page["meta"]["total"] == 10 and page["meta"]["paging_complete"]
    assert run("--limit", "1", responses=[first, variant(DETAIL, 0)])["meta"]["next_offset"] == 1
    run("--offset", "8", responses=[first, first], code=6)
    run("--offset", "8", responses=[first, (FIX / "empty.html").read_text()], code=6)
    run("--offset", "8", responses=[first, last], code=6, redirects={cli.SOURCE + "&page=1": cli.SOURCE})
    # Past the last page the live portal retains the count and pager.
    beyond = header + '<p>No records available</p><li class="pager__item" aria-current="page">2</li></html>'
    run("--offset", "18", responses=[beyond], code=2)
    run("--offset", "9", responses=[beyond], code=6)
    run("--offset", "8", responses=[first, beyond], code=6)
    run(responses=[first.replace("pager__next", "other")], code=6)


def project_context():
    pin = '<div><span class="icon icon--pin"></span>1–3 First St &amp;Amp; 5 Second St</div>'
    page = PAGE.replace("</h3>", "</h3>" + pin).replace("Bombo Quarry", "Kāpiti’s Quarry –")
    fields = ('<b>Main Project</b><div>SSD-101</div>'
              '<b>Development Type</b><div><div class="field field-field-development field-type-list-string">'
              'Arts &amp; Culture</div></div>')
    detail = DETAIL.replace("Bombo Quarry", "Kapiti's Quarry -").replace('class="project__details">',
                'class="project__details">' + fields)
    result = run(responses=[page, detail])
    row, = result["results"]
    assert row["location"] == "1–3 First St & 5 Second St"
    assert row["development_type"] == "Arts & Culture" and row["main_project_number"] == "SSD-101"
    assert row["project"].startswith("Kāpiti’s Quarry –")
    with patch.object(cli, "query", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert all(row[field] in out.getvalue() for field in ("location", "development_type", "main_project_number"))
    run(responses=[page, detail.replace("Kapiti", "Elsewhere")], code=6)
    related = DETAIL.replace("</html>", '<div id="url">' + fields + '</div></html>')
    item, = run(responses=[PAGE.replace("</h3>", "</h3>" + pin * 2), related])["results"]
    assert item["location"] is item["development_type"] is item["main_project_number"] is None
    # An unrelated panel may follow the final card or details without an id="url" marker.
    outside = DETAIL.replace("</html>", '<div class="related">' + fields + '</div></html>')
    trailing = PAGE.replace("</html>", pin + "</html>")
    item, = run(responses=[trailing, outside])["results"]
    assert item["location"] is item["development_type"] is item["main_project_number"] is None
    for hidden in ("<!--" + fields + "-->", "<script>" + fields + "</script>"):
        page = DETAIL.replace("<b>Application Number", hidden + "<b>Application Number")
        item, = run(responses=[PAGE, page])["results"]
        assert item["development_type"] is item["main_project_number"] is None


def mixed():
    header, card = PAGE.replace("1 result", "3 results").split('<div class="card ">')
    card = '<div class="card ">' + card.split("</html>")[0]
    second = variant(card, 2)
    page = header + card + second + variant(card, 3) + "</html>"
    missing = variant(DETAIL, 2).replace("Exhibition Start-End Date", "Unknown")
    stale = variant(DETAIL, 2).replace("2027-02-05", "2026-12-19").replace("05/02/2027", "19/12/2026")
    for bad in (missing, stale):
        data = run("--limit", "2", responses=[page, DETAIL, bad])
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        assert meta["skipped"][0]["number"] == "SSD-2" and meta["skipped"][0]["reason"]
        assert meta["next_offset"] == meta["consumed"] == 2 and not meta["paging_complete"]
        assert data["results"][0]["number"] == "SSD-97158458"
    for status in (404, 410):
        gone = cli.nzfetch.UnexpectedReply(f"HTTP {status}")
        gone.status = status
        data = run(responses=[page, DETAIL, gone, variant(DETAIL, 3)])
        assert [r["number"] for r in data["results"]] == ["SSD-97158458", "SSD-3"]
        meta = data["meta"]
        assert meta["partial"] and meta["consumed"] == 3 and meta["paging_complete"]
        assert meta["skipped"][0]["number"] == "SSD-2" and str(status) in meta["skipped"][0]["reason"]
        run(responses=[gone], code=5)
        limited = cli.nzfetch.FetchError(f"HTTP {status}")
        limited.status = status
        limited.retry_after = "60"
        run(responses=[page, DETAIL, limited], code=5)
    run(responses=[page, DETAIL, cli.nzfetch.RateLimited("429")], code=4)
    run(responses=[page, DETAIL, cli.nzfetch.Blocked("403")], code=4)
    run(responses=[page, DETAIL, cli.nzfetch.FetchError("timeout")], code=5)
    bad_card = page.replace(second, second.replace("card__sub", "other"))
    assert not run("--limit", "1", responses=[bad_card, DETAIL])["meta"]["partial"]
    data = run(responses=[bad_card, DETAIL, variant(DETAIL, 3)])
    assert data["meta"]["skipped"][0]["number"] == "SSD-2"
    assert data["meta"]["paging_complete"] and data["meta"]["partial"] and len(data["results"]) == 2
    run(responses=[page.replace(second, card)], code=6)


def hostile():
    for args in [("--offset", "-1"), ("--limit", "4"), ("--council", "unknown"), ("--offset", "1")]:
        run(*args, code=2)
    for old, new in [("SSD-", "SSI-"), ("17/12", "16/12"), ("Exhibition</div>", "Assessment</div>"),
                     ("</html>", ""), ("Application Number", "Other"), ("bombo-", "other-")]:
        run(responses=[PAGE, DETAIL.replace(old, new)], code=6)
    for old, new in [("1 result", "0 results"), ("1 result", "2 results"),
                     ("card__sub", "other"), ("selected=", "ignored=")]:
        run(responses=[PAGE.replace(old, new)], code=6)
    run(today="2027-02-06", code=6)
    run(today="2026-12-16", code=6)
    run(responses=[cli.nzfetch.Blocked("403")], code=4)
    run(responses=[cli.nzfetch.FetchError("timeout")], code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(responses=[PAGE, limited], code=4)["error"]["retry_after"] == "60"


def check_empty():
    blank = (FIX / "empty.html").read_text()
    with_pager = (FIX / "empty-page.html").read_text()
    assert run(responses=[with_pager])["results"] == []
    run(responses=[with_pager.replace("</nav>", "Next</nav>")], code=6)
    run(responses=["Maintenance" + with_pager], code=6)
    run(responses=['<option value="1" selected="selected">Albury City</option>' + with_pager], code=6)
    url = cli.SOURCE + "&page=0"
    canonical = cli.ROOT + cli.PATH + "/?page=0&status=Exhibition"
    data = run(responses=[blank], redirects={url: canonical})
    assert data["results"] == [] and data["meta"]["total"] == 0
    assert "No projects listed" in data["meta"]["warning"]
    run("--offset", "1", responses=[blank], code=2)
    for final in (cli.ROOT, cli.ROOT + cli.PATH + "?page=0", url + "&page=1",
                  url.replace("Exhibition", "All"), url.replace("projects?", "other?")):
        run(responses=[blank], code=6, redirects={url: final})
    run(code=6, redirects={url: cli.ROOT})
    for bad in (blank.replace("Exhibition", "Other"), blank.replace("</main>", "Unavailable</main>"),
                blank.replace("</main>", "<a rel='next'></a></main>"), PAGE.replace("card ", "other "),
                blank.replace("No records available", "Unavailable"), blank + PAGE,
                PAGE.split('<div class="card ">')[0].replace("1 result", "0 results") + "</html>"):
        run(responses=[bad], code=6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    fixtures()
    project_context()
    mixed()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
