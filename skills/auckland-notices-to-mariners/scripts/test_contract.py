#!/usr/bin/env python3
"""Offline AT notice checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/listing.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 24)


def offline(term, page=PAGE, final=cli.SOURCE_URL):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), patch.object(cli.nztime, "now", return_value=NOW):
        return cli.lookup(["search", term, "--json"])


def fixtures():
    assert "14 days" in offline("test", page=PAGE.replace("22/12", "22/10"))["meta"]["note"]
    response = offline("tamaki")
    notice, = response["results"]
    assert notice["number"] == "53-26" and notice["subtitle"] == "Test"
    assert notice["text"] == "Example Tāmaki & test\nSecond paragraph\nFinal note"
    assert offline("53 – 26")["results"] == [notice]
    assert response["meta"]["latest_data"] == "2026-12-22"
    assert response["meta"]["weekly_summary_url"].endswith("22-december.pdf")


def notice_search():
    section = PAGE[PAGE.index("<at-accordion-section>"):PAGE.index("</at-accordion>")]
    image = ('<at-supporting-image image-alt="Map of Te Āwa’s Bay" '
             'image-caption="Test—caption"></at-supporting-image>')
    second = (section.replace("53 &#x2013; 26", "07‑26").replace("1-0", "1-1")
              .replace("</at-accordion-panel>", image + "</at-accordion-panel>"))
    page = PAGE.replace(section, section.replace("53 ", "17 ") + second)
    for term in ("7–26", "“7‑26”", "07-26", "Te Awa's Bay", "test-caption"):
        notice, = offline(term, page)["results"]
        assert notice["number"] == "07-26"
        assert notice["images"] == [{"alt": "Map of Te Āwa’s Bay", "caption": "Test—caption"}]
        assert "Map" not in notice["text"]
    assert offline("7–26", page.replace(second, ""))["error"]["code"] == 2
    with patch.object(cli, "lookup", return_value=offline("test-caption", page)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["search", "test-caption"]) == 0
    assert "Image description: Map of Te Āwa’s Bay Test—caption" in out.getvalue()

    for bad in (section.replace("panel-u-", "bad-", 1), section.replace("Final note", ""),
                section.replace("</at-accordion-panel>", "<p>Other text</p></at-accordion-panel>")):
        mixed = PAGE.replace(section, bad + second)
        data = offline("test", mixed)
        assert [row["number"] for row in data["results"]] == ["07-26"]
        meta = data["meta"]
        assert meta["total_listed"] == 2 and meta["total"] == 1 and not meta["paging_complete"]
        assert meta["skipped_count"] == 1 and meta["skipped"] == ["53 – 26 Fixture"]
        assert "53 – 26 Fixture" in meta["note"] and "Skipped 1" in meta["note"]
        assert offline("53-26", mixed)["error"]["code"] == 6


def numeric_text():
    page = PAGE.replace("Final note", "Position (36 50.711, 174 41.212)")
    for query in ("36 50", "174 41"):
        assert offline(query, page)["results"] == offline("53-26", page)["results"]
    assert offline("174-41", page)["error"]["code"] == 2


def image_attributes():
    image = """<at-supporting-image image-alt='Bay > river' image-caption = "Tāmaki &amp; test"></at-supporting-image>"""
    page = PAGE.replace("</at-accordion-panel>", image + "</at-accordion-panel>")
    notice, = offline("Bay > river", page)["results"]
    assert notice["images"] == [{"alt": "Bay > river", "caption": "Tāmaki & test"}]


def duplicate_number():
    section = PAGE[PAGE.index("<at-accordion-section>"):PAGE.index("</at-accordion>")]
    broken = section.replace("53 ", "053 ").replace("1-0", "1-1").replace("Final note", "")
    assert offline("53-26", PAGE.replace(section, section + broken))["error"]["code"] == 6


def pagination():
    for more in ('<a rel="alternate next" href="/list/2">Next</a>', '<button>Load more</button>',
                 '<a href="/notices/page/2">Next</a>'):
        assert offline("test", PAGE.replace("</html>", more + "</html>"))["error"]["code"] == 6


def hostile():
    assert offline("00-19")["error"]["code"] == 2
    assert offline("")["error"]["code"] == 2
    section = PAGE[PAGE.index("<at-accordion-section>"):PAGE.index("</at-accordion>")]
    assert offline("test", PAGE.replace("</html>", '<a href="?view=list&amp;page=2">More</a>' + "</html>"))["error"]["code"] == 6
    assert offline("test", final=cli.SOURCE_URL + "/")["results"]
    assert offline("test", final=cli.SOURCE_URL.rsplit("/", 1)[0])["error"]["code"] == 6
    empty = PAGE.replace(section, "")
    result = offline("test", empty)
    assert result["results"] == [] and "No local notices listed" in result["meta"]["note"]
    for bad in ("", PAGE + "</html>", PAGE.replace(section, section + "Unknown layout"),
                empty.replace("</html>", "502 Bad Gateway</html>"),
                empty.replace("</html>", "Something went wrong</html>"), empty.replace("</html>", "Service unavailable</html>"),
                PAGE[:-10], PAGE.replace(section, "unavailable"), PAGE.replace(section, section * 2),
                PAGE.replace("panel-u-", "changed-", 1), PAGE.replace("</at-text-block>", "", 1),
                PAGE.replace(section, section + "Load more"), PAGE + '<a href="?page=2">More</a>',
                PAGE.replace("22 December 2026", "30 December 2026"), "access denied"):
        result = offline("test", bad)
        assert not result["results"] and result["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.lookup(["search"])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    notice_search()
    numeric_text()
    image_attributes()
    duplicate_number()
    pagination()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
