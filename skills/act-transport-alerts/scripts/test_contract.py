#!/usr/bin/env python3
"""Offline CLI and parser checks for service updates."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import INDEX, NOTICE_ID, NOTICE, NOW, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=INDEX, failure=None, expected=0, redirect=None):
    url = cli.PREFIX + NOTICE_ID if "--detail" in args else cli.INDEX
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=failure,
            return_value=(page.encode(), "text/html", redirect or url)
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    else:
        assert meta["source_url"] == url and meta["paging_complete"]
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    listing = invoke("--match", "StAnD")
    assert listing["meta"]["matched"] == 1 and listing["meta"]["total_on_page"] == 2
    assert invoke("--match", "example")["meta"]["matched"] == 2
    assert invoke("--detail", NOTICE_ID, page=NOTICE)["meta"]["latest_data"] == "2026-12-18"
    for replacement in ("2039", "bad"):
        broken = INDEX.replace("2019", replacement)
        partial = invoke("--match", "stand", page=broken)
        assert partial["results"] == listing["results"]
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total_on_page"] == 2
        assert meta["skipped"][0]["id"] == "other/sample" and meta["skipped"][0]["reason"]
        invoke("--match", "diversion", page=broken, expected=6)
        invoke(page=broken.replace("16 Dec 2026", "16 Dec 2039"), expected=6)
    assert not listing["meta"]["partial"]
    for args in (["--match", "  "], ["--match", "xyz"], ["--detail", "https://example.org"],
                 ["--detail", "../test"], ["--detail", NOTICE_ID, "--match", "test"]):
        invoke(*args, expected=2)
    assert "24 hours" in invoke(page=INDEX.replace("19 December", "17 December", 1))["meta"]["scope"]
    grouped = INDEX.replace("Test stop &amp; stand", "Routes 74 and 75").replace(
        NOTICE_ID, "city/routes-74-and-75-bus-stops-1630-and-1631")
    for term in ("Route 75", "Routes 75", "1630", "bus stop 1631", "Stop—1630", "stops 1631"):
        assert invoke("--match", term, page=grouped)["meta"]["matched"] == 1
    for term in ("Route 7", "Routes 7", "stop 163", "Route 1630"):
        invoke("--match", term, page=grouped, expected=2)
    assert invoke("--substring", "Routes 7", page=grouped)["meta"]["matched"] == 1
    assert invoke("--match", "75", page=INDEX.replace("Region: Example", "Region: Zone 75"))["meta"]["matched"] == 1
    comma = grouped.replace("74 and 75", "73,74, and 75")
    assert invoke("--match", "Route 75", page=comma)["meta"]["matched"] == 1
    wrapped = INDEX.replace("<article>", "<del><article>", 1).replace("</article>", "</article></del>", 1)
    invoke(page=wrapped, expected=6)
    withdrawn = INDEX.replace('<div class="news-feed', '<del><div class="news-feed').replace("</main>", "</del></main>")
    invoke(page=withdrawn, expected=6)
    invoke(page=INDEX.replace("</html>", '<a href="?page=2">Next</a></html>'), expected=6)
    src = "https://www.transport.act.gov.au/__data/assets/image/123/map.png"
    images = NOTICE.replace('<img alt="Test map">', f'<img src="{src}" alt="Stop &amp; stand">'
                            '<img src="https://example.org/a.png">')
    row = invoke("--detail", NOTICE_ID, page=images, redirect=cli.PREFIX + NOTICE_ID)["results"][0]
    assert row["images"] == [{"url": src, "alt": "Stop & stand"}]
    for old, new in [("Region:", "Area:"), ("Posted:", "Updated:"), ("<date>", ""),
                     ("Example diversion", "<del>Example diversion</del>"),
                     ("other/sample", NOTICE_ID), (cli.PREFIX, "https://example.org/")]:
        broken = INDEX.replace(old, new, 1)
        result = invoke(page=broken)
        assert len(result["results"]) == result["meta"]["skipped_count"] == 1
        assert result["meta"]["skipped"][0]["id"]
        invoke("--match", "none", page=broken, expected=6)
    for old, new in [("<article>", "<section>"), ("14:25", "15:25"),
                     ("</main>", '<a rel="next">More</a></main>'), ("<hr>", ""),
                     ("Region:", "Area:"), ("Posted:", "Updated:")]:
        assert old in INDEX
        invoke(page=INDEX.replace(old, new), expected=6)
    for page in ("", INDEX[:-25], "<html><main></main></html>"):
        invoke(page=page, expected=6)
    for bad in (NOTICE.replace("20 December", "<del>20 December</del>"),
                NOTICE.replace("dateModified", "bad"), NOTICE.replace("</main>", ""),
                NOTICE.replace("</html>", ""), NOTICE.replace("2026-12-18", "2026-12-20"),
                NOTICE.replace("<p>", "<script>"), NOTICE.replace("<p>", "<section>")):
        invoke("--detail", NOTICE_ID, page=bad, redirect=cli.PREFIX + NOTICE_ID, expected=6)
    invoke(redirect=cli.INDEX + "/other", expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


def check_empty():
    empty = INDEX.split('<div class="item')[0] + "</div></main></html>"
    data = invoke("--match", "Route 75", page=empty)
    assert data["results"] == [] and "No notices listed" in data["meta"]["scope"]
    with patch.object(cli, "datetime", Clock), redirect_stdout(io.StringIO()) as out, patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.INDEX)):
        assert cli.main([]) == 0
    assert "No notices listed" in out.getvalue() and cli.INDEX in out.getvalue()
    for bad in (empty.replace("</div>", "Unable to load</div>"), empty.replace("</div>", ""),
                empty.replace("<main", "<!--<main").replace("</main>", "</main>-->"),
                empty.replace("</main>", "Service unavailable</main>")):
        invoke(page=bad, expected=6)
    invoke(redirect=cli.INDEX + "/")
    invoke("--detail", NOTICE_ID, page=NOTICE, redirect=cli.PREFIX + NOTICE_ID + "/")
    invoke("--detail", NOTICE_ID, page=NOTICE, redirect=cli.INDEX, expected=6)
    invoke(page=INDEX.replace("<article>", "<aside>"), expected=6)

    invoke(page="<link rel='next' href='?page=2'>" + empty, expected=6)


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    main()
