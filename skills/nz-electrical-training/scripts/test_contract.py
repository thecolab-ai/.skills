#!/usr/bin/env python3
"""Exercise EWRB directory parsing and cumulative paging offline."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/providers.html").read_text(encoding="utf-8")
FIRST = (PAGE.split('<li class="c-provider-list__item" id="training-provider-item-2">')[0]
         + '</ul></div><div class="c-provider-list-pagination"><a href="' + cli.PATH
         + '?start=1">Show more training providers</a></div></div></article></html>')


def offline(*args, pages=(FIRST, PAGE), year=2026):
    with patch.object(cli, "fetch_text", side_effect=pages), patch.object(
            cli.nztime, "now", return_value=datetime(year, 12, 23)):
        return cli.lookup([*args, "--json"])


def fixtures():
    empty = PAGE[:PAGE.index("<li ")] + PAGE[PAGE.rindex("</ul>"):]
    for bad in (empty, empty.replace("</ul>", "Unavailable</ul>"), empty + "<a rel='next'>",
                PAGE.replace("c-provider-list__item", "other")):
        assert offline(pages=(bad,))["error"]["code"] == 6
    assert offline(pages=(FIRST, empty))["error"]["code"] == 6
    assert offline(pages=(FIRST, PAGE + "<link rel='next'>"))["error"]["code"] == 6
    paged = PAGE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>')
    assert offline(pages=(FIRST, paged))["error"]["code"] == 6
    paged = PAGE.replace('</html>', '<a href="?page=2">2</a></html>')
    assert offline(pages=(FIRST, paged))["error"]["code"] == 6
    for path in (cli.PATH, cli.SOURCE_URL):
        paged = PAGE.replace("</html>", f'<a href="{path}?page=2">2</a></html>')
        assert offline(pages=(FIRST, paged))["error"]["code"] == 6
    extra = f'<a href="{cli.PATH}?start=3">Next</a>'
    assert offline(pages=(FIRST, PAGE.replace("</article>", "</article>" + extra)))["error"]["code"] == 6
    m = offline()["meta"]
    assert m["total"] == m["returned"] == 3 and not m["skipped"] and m["partial"] and m["warnings"]
    assert m["latest_data"] == "2025-08-14" and m["pages"][-1].endswith("?start=1")
    ara, = offline("--region", "Timaru", "--course", "theory")["results"]
    assert ara["provider"] == "Ara Institute of Canterbury" and "Christchurch" in ara["regions"]
    assert ara["note_excerpts"] == ["On demand subject to numbers"]
    kiwi, = offline("--region", "Whangārei", year=2025)["results"]
    assert "Rail sector only" in kiwi["provider"] and kiwi["courses"] == ["Competency programme"]
    otago, = offline("--provider", "Otago Polytechnic")["results"]
    assert otago["regions"] == ["Dunedin"] and len(otago["courses"]) == 7


def hostile():
    for value in (" ", "\u0304", "missing"):
        assert offline("--region", value)["error"]["code"] == 2
    for pages in ((FIRST, FIRST), (FIRST, PAGE.replace("Ara", "Changed")),
                  (PAGE[:-15],), (PAGE.replace("2025-08", "2027-08"),),
                  (FIRST.replace("start=1", "start=2"),), ("blocked",)):
        result = offline(pages=pages)
        assert not result["results"] and result["error"]["code"] == 6
    for bad in ("", "�", "<s>Dunedin</s>"):
        page = PAGE.replace(">Dunedin</p>", ">" + bad + "</p>")
        m = offline(pages=(FIRST, page))["meta"]
        assert m["skipped_count"] == 1 and m["returned"] == 2
        assert m["skipped"][0]["provider"] == "Otago Polytechnic"
        assert offline("--provider", "Otago", pages=(FIRST, page))["error"]["code"] == 6
    card = '<li class="c-provider-list__item"'
    for page in (PAGE.replace(">Electricians Theory</li>",
                              '><span style="visibility:hidden">Electricians Theory</span></li>', 1),
                 PAGE.replace(card, '<li hidden class="c-provider-list__item"', 1)):
        m = offline(pages=(FIRST, page), year=2025)["meta"]
        assert m["partial"] and m["returned"] == 2 and m["skipped_count"] == 1
        assert m["skipped"][0]["provider"] == "Ara Institute of Canterbury"
        assert offline("--provider", "Ara", pages=(FIRST, page))["error"]["code"] == 6
    visible = PAGE.replace(card, '<li lang="en" class="c-provider-list__item"', 1)
    assert offline(pages=(FIRST, visible))["meta"]["returned"] == 3
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        result = offline(pages=(FIRST, exc))
        assert result["error"]["code"] == code and not result["results"]
        assert result["error"].get("retry_after") == exc.retry_after


def check_notes():
    from contextlib import redirect_stdout
    import io

    ara, = offline("--note", "‘On–demānd’", "--region", "Timaru")["results"]
    assert ara["note_details"] == [{"heading": "Safety training:", "text": "On demand subject to numbers"}]
    assert offline("--note", " ’ ")["error"]["code"] == 2
    page = PAGE.replace("Safety training:", "Other private text").replace(
        "On demand subject to numbers", "Online training only")
    data = offline("--note", "Online", pages=(page,))
    assert data["results"][0]["note_details"] == [{"heading": None, "text": "Online training only"}]
    assert "Other private text" not in str(data)
    assert "omitted" in offline("--note", "Other", pages=(page,))["error"]["message"]
    assert offline("--course", "Online", pages=(page,))["error"]["code"] == 2
    with patch.object(cli, "fetch_text", return_value=PAGE), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--provider", "Ara", "--course", "Theory"]) == 0
    assert "Safety training: On demand subject to numbers" in out.getvalue()
    gap = PAGE.replace("<p>On demand", "<h4>Other course</h4><p>On demand")
    row, = offline("--note", "demand", pages=(gap,))["results"]
    assert row["note_details"][0]["heading"] is None
    damaged = PAGE.replace("On demand", "On dem�nd")
    result = offline("--note", "demand", pages=(FIRST, damaged))
    assert result["error"]["code"] == 6 and result["meta"]["skipped_count"] == 1


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    first = (FIRST.encode(), "text/html", cli.SOURCE_URL)
    for final in (cli.SOURCE_URL, cli.SOURCE_URL + "?start=2", cli.SOURCE_URL + "?start=1&start=0"):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, (PAGE.encode(), "text/html", final)]):
            assert cli.lookup([])["error"]["code"] == 6
    last = (PAGE.encode(), "text/html", cli.SOURCE_URL.rstrip("/") + "?start=%31")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, last]):
        assert cli.lookup([])["meta"]["returned"] == 3


if __name__ == "__main__":
    check_redirects()
    check_notes()
    from contract_test import audit_skill

    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
