#!/usr/bin/env python3
"""Exercise real TAIC page excerpts offline."""
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
SEARCH = (FIXTURES / "search.html").read_text(encoding="utf-8")
DETAIL = (FIXTURES / "inquiry.html").read_text(encoding="utf-8")
QUERY = ["search", "Manahau", "--json"]
GET = ["get", "MO-2024-205", "--json"]


def offline(args, body, final=None):
    def fetch(url, **kwargs):
        return body.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        return cli.run(args)


def fixtures():
    page = offline(QUERY, SEARCH)
    assert page["meta"]["total"] == 3 and page["meta"]["paging_finished"]
    assert page["meta"]["retrieved_at"].endswith("Z")
    first = page["results"][0]
    assert first["number"] == "MO-2024-205" and first["incident_date"] == "2024-08-31"
    assert first["status"] == "In progress" and first["published_date"] == "2026-12-18"
    row = offline(GET, DETAIL)["results"][0]
    assert first.items() <= row.items()
    assert row["jurisdiction"] == "New Zealand"
    assert row["reports"][0]["url"].endswith("MO-2024-205%20Final%20Report.pdf")

    interim = """<div class="extra download-report download-report--interim">
        <span class="download-report__label">Download interim report</span>
        <a href="/sites/default/files/reports/interim.pdf">Interim report</a>
        </div>"""
    both = DETAIL.replace("</div>\n</header>", interim + "</div>\n</header>")
    links = offline(GET, both)["results"][0]["reports"]
    assert links == row["reports"] + [{"label": "Download interim report",
                                      "url": cli.ROOT + "/sites/default/files/reports/interim.pdf"}]
    empty = re.sub(r'<div class="download-report">.*?</div>', "", DETAIL, flags=re.S)
    unlinked = offline(GET, empty)["results"][0]
    assert unlinked["published_date"] == "2026-12-18" and unlinked["reports"] == []
    assert unlinked["report_note"] and row["report_note"] is None


def hostile():
    page2 = SEARCH.replace("1-3", "13-15").replace("of <strong>3", "of <strong>15")
    assert offline([*QUERY, "--page", "2"], page2)["meta"]["first"] == 13
    blank = re.sub("<section ([^>]*)>.*?</section>", r"<section \1></section>", SEARCH, flags=re.S)
    assert offline(QUERY, blank)["error"]["code"] == 6
    assert offline(QUERY, SEARCH, cli.INDEX)["error"]["code"] == 6
    assert offline(GET, DETAIL, cli.INDEX)["error"]["code"] == 6
    assert offline([*QUERY, "--page", "2"], page2, cli.request(QUERY)[0])["error"]["code"] == 6
    link = '<a href="?search_api_fulltext=Manahau&amp;page=1" title="Go to next page" rel="next">'
    first = SEARCH.replace("of <strong>3", "of <strong>4")
    with patch.object(cli, "PAGE_SIZE", 3):
        assert offline(QUERY, first)["error"]["code"] == 6
        paged = first.replace("</section>", link + "</a></section>")
        assert offline(QUERY, paged)["meta"]["next_page"] == 2
        assert offline(QUERY, paged.replace("search_api_fulltext=Manahau&amp;", ""))["error"]["code"] == 6
    for damaged in (SEARCH.replace("card__pill", "different", 1),
                    SEARCH.replace("31 Aug 2024", "31 Feb 2024")):
        result = offline(QUERY, damaged)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["returned"] == 2 and result["meta"]["total"] == 3
        assert "MO-2024-205" in result["meta"]["skipped"][0]
    for args, body in (
        (QUERY, "</html>"), (QUERY, SEARCH[:-10]), (QUERY, page2),
        (QUERY, SEARCH.replace("card__pill", "different")),
        (QUERY, SEARCH.replace("of <strong>3", "of <strong>5")),
        (QUERY, SEARCH.replace('value="Manahau"', 'value=""')),
        ([*QUERY, "--mode", "rail"], SEARCH),
        (GET, DETAIL.replace(".pdf", ".exe")),
        (GET, DETAIL.replace("download-reports-container", "missing")),
        (GET, DETAIL.replace('class="download-report"', 'class="other"')),
        (GET, DETAIL.replace('href=', 'data-src=')),
        (GET, DETAIL.replace("MO-2024-205", "RO-2024-205")),
    ):
        result = offline(args, body)
        assert not result["results"] and result["error"]["code"] == 6
    for args in (["search", "--mode", "road"], ["search", "--page", "0"], ["get", "../"]):
        assert offline(args, "")["error"]["code"] == 2
    missing = cli.nzfetch.FetchError("404")
    missing.status = 404
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=missing):
        assert cli.run(GET)["error"]["code"] == 2
        assert cli.run(QUERY)["error"]["code"] == 5
        missing.asked_to_wait = True
        assert cli.run(GET)["error"]["code"] != 2
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.run(QUERY)
            assert result["error"]["code"] == code and not result["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert result["error"]["retry_after"] == "30"


def check_filters():
    assert offline(["get", "mo–2024‑205"], DETAIL)["results"][0]["number"] == "MO-2024-205"
    assert cli.request(["search", "MO–2024–205"])[1].keyword == "MO-2024-205"
    assert cli.request(["search", "--status", "In progress"])[1].status == "in-progress"
    assert offline(["search", "’—"], SEARCH)["error"]["code"] == 2
    for term, normal in (("Hawke’s–Bay", "hawkes bay"), ("Kaikōura", "kaikoura")):
        literal = SEARCH.replace('value="Manahau"', f'value="{term}"')
        assert offline(["search", term], literal)["meta"]["keyword"] == term
        assert offline(["search", term], SEARCH)["error"]["code"] == 6
        body = SEARCH.replace('value="Manahau"', f'value="{normal}"')
        result = offline(["search", "--plain", term], body)
        assert result["meta"]["keyword"] == normal and result["meta"]["returned"] == 3
        assert offline(["search", "--plain", term], SEARCH)["error"]["code"] == 6
    assert cli.request(["search", "RO-2023"])[1].keyword == "RO-2023"
    filters = ('<input name="field_jurisdiction[10]" value="10">'
               '<input name="field_jurisdiction[11]" value="11" checked="checked">')
    args = QUERY + ["--jurisdiction", "New Zealand"]
    result = offline(args, filters + SEARCH)
    assert result["meta"]["jurisdiction_filter"] == "new-zealand"
    assert "field_jurisdiction%5B11%5D=11" in result["meta"]["source_url"]
    assert offline(QUERY, filters + SEARCH)["error"]["code"] == 6
    assert offline(args, SEARCH)["error"]["code"] == 6
    assert offline([*QUERY, "--mode", "maritime"], SEARCH)["error"]["code"] == 6
    assert offline(args, filters + SEARCH, cli.request(QUERY)[0])["error"]["code"] == 6
    empty = (FIXTURES / "empty.html").read_text()
    international = filters.replace(' checked="checked"', '').replace('value="10"', 'value="10" checked')
    query = ["search", "zzzxqnomatch93", "--jurisdiction", "international"]
    assert offline(query, international + empty)["meta"]["total"] == 0
    assert offline(query, filters + empty)["error"]["code"] == 6
    assert offline(query, empty)["error"]["code"] == 6
    assert "field_jurisdiction%5B10%5D=10" in cli.search_url(cli.request(query)[1], 2)


def check_empty():
    import io
    from contextlib import redirect_stdout
    counted = SEARCH.split('<div class="card card-type')[0].replace("1-3", "0-0").replace("of <strong>3", "of <strong>0")
    counted += "</div></section></html>"
    assert offline(QUERY, counted)["meta"]["total"] == 0
    assert offline(QUERY, counted.replace("</html>", "Maintenance</html>"))["error"]["code"] == 6
    wrong = '<input checked name="field_mode[262]" value="262">' + counted
    assert offline(QUERY, wrong)["error"]["code"] == 6
    assert offline([*QUERY, "--page", "2"], counted)["error"]["code"] == 2
    for bad in (counted.replace("0-0", "1-1"), counted.replace("<output", "Unavailable<output"),
                counted.replace("</section>", '<a rel="next"></a></section>')):
        assert offline(QUERY, bad)["error"]["code"] == 6
    empty = (FIXTURES / "empty.html").read_text()
    filtered = (FIXTURES / "empty-filtered.html").read_text()
    query = ["search", "zzzxqnomatch93"]
    url = cli.request(query)[0]
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", url)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(query + flags) == 0
        assert "none listed" in out.getvalue().lower()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["total"] == 0
            assert data["meta"]["paging_finished"] and data["meta"]["next_page"] is None
    args = query + ["--mode", "rail", "--status", "published"]
    canonical = cli.INDEX + "/?field_status[260]=260&field_mode[262]=262&search_api_fulltext=zzzxqnomatch93"
    assert offline(args, filtered, canonical)["meta"]["total"] == 0
    assert offline(args, filtered, url)["error"]["code"] == 6
    assert offline(args, empty)["error"]["code"] == 6
    assert offline(args, filtered.replace('value="262"', 'value="9"'))["error"]["code"] == 6
    assert offline(query, empty.replace("</main>", "Maintenance</main>"))["error"]["code"] == 6
    assert offline(query, filtered)["error"]["code"] == 6
    assert offline(query, empty, cli.ROOT + "/?" + url.split("?")[1])["error"]["code"] == 6
    assert offline([*query, "--page", "2"], empty)["error"]["code"] == 2
    for bad in ("", "<!--" + empty + "-->", empty.replace("</section>", "Unavailable</section>"),
                empty.replace("zzzxqnomatch93", "other"), empty.replace("field_mode", "old"),
                empty.replace("</section>", '<output class="results-count">0-0 of 0 results</output></section>')):
        assert offline(query, bad)["error"]["code"] == 6
    detail = (FIXTURES / "no-reports.html").read_text()
    args = ["get", "AO-2026-011"]
    assert offline(args, detail)["results"][0]["reports"] == []
    bad = detail.replace('download-reports-container">', 'download-reports-container">Unavailable')
    assert offline(args, bad)["error"]["code"] == 6
    # The unfiltered pager includes defaults absent from the requested URL.
    assert cli.destination(cli.INDEX + "?type=investigation&search_api_fulltext=&page=1") == (
        cli.destination(cli.INDEX + "?page=1"))


if __name__ == "__main__":
    check_filters()
    check_empty()
    audit = audit_skill(SKILL)
    fixtures()
    hostile()
    print(json.dumps(audit))
    raise SystemExit(0 if audit["ok"] else 1)
