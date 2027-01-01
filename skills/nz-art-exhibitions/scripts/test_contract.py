#!/usr/bin/env python3
"""Test first page integrity and article footer parsing offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["grid"] + F["card"] + "</div></html>"


def invoke(code, response, *args, detail=F["detail"]):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: ((response if url == cli.URL else detail).encode(), "text/html", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--region", "lower-south-island", "--query", "Cerulean")
    assert not data["meta"]["paging_complete"] and data["meta"]["total_on_page"] == 1
    row, = data["results"]
    assert row["title"] == "Cerulean @ Astor Bristed"
    assert row["slug"] == "cerulean-astor-bristed"
    event, = invoke(0, PAGE, "--show", row["slug"])["results"]
    assert event["dates"] == "3 December 2026 – 31 January 2027"
    assert event["venue_lines"][1] == "Kā-muriwai Arrowtown"
    check_date_ranges()
    check_credits()
    check_mixed_cards()


def check_mixed_cards():
    extra = F["card"].replace("cerulean-astor-bristed", "other-show").replace("Cerulean", "Other")
    malformed = extra + '<h1 class="extra">Duplicate heading</h1></div>'
    partial = invoke(0, PAGE.replace(F["card"], malformed + F["card"]))
    assert partial["meta"]["skipped"] == ["1 (Other @ Astor Bristed)"]
    assert partial["meta"]["returned"] == 1
    repeated = PAGE.replace(F["card"], F["card"] + "</div>" + (extra + "</div>") * 2)
    assert invoke(0, repeated)["meta"]["skipped_positions"] == [2, 3]
    for bad in (extra.replace("region-lower-south-island", ""),
                extra.replace("region-", "region-online region-"),
                extra.replace("href=", "title="), extra.replace("<h1 ", "<h2 ")):
        mixed = PAGE.replace(F["card"], bad + "</div>" + F["card"])
        for args in ([], ["--region", "lower-south-island", "--query", "Cerulean"]):
            data = invoke(0, mixed, *args)
            assert [r["slug"] for r in data["results"]] == ["cerulean-astor-bristed"]
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped_positions"] == [1]
            assert meta["total_on_page"] == 2 and meta["returned"] == 1 and not meta["paging_complete"]
        missing = invoke(6, mixed, "--query", "Other")
        assert missing["meta"]["skipped_positions"] == [1] and "skipped" in missing["error"]["message"]


def check_date_ranges():
    for label in ("2 – 23 December 2026", "18-21 February 2027", "4 March — 23 May 2027"):
        detail = F["detail"].replace("3 December 2026 – 31 January 2027", label)
        event, = invoke(0, PAGE, "--show", "cerulean-astor-bristed", detail=detail)["results"]
        assert event["dates"] == label


def check_credits():
    for credits in ("PHOTO: SUPPLIED", "WORDS: SUPPLIED<br>PHOTOS: SUPPLIED",
                    "Words: supplied</p><p>Image: supplied"):
        detail = F["detail"].replace("</div>", f"<p>{credits}</p></div>")
        event, = invoke(0, PAGE, "--show", "cerulean-astor-bristed", detail=detail)["results"]
        assert event["venue_lines"] == ["ASTOR BRISTED", "Kā-muriwai Arrowtown", "Aotearoa New Zealand"]
    short = F["detail"].replace("Kā-muriwai Arrowtown<br>Aotearoa New Zealand", "PHOTO: SUPPLIED")
    invoke(6, PAGE, "--show", "cerulean-astor-bristed", detail=short)


def check_extra_heading():
    extra = F["card"].replace("cerulean-astor-bristed", "other-show").replace("Cerulean", "Other")
    mixed = PAGE.replace(F["card"], extra + "<h1>Another heading</h1></div>" + F["card"])
    assert invoke(0, mixed)["meta"]["skipped_positions"] == [1]


def check_labels_and_online():
    assert invoke(0, PAGE, "--region", "Lower–SOUTH island")["meta"]["returned"] == 1
    auckland = PAGE.replace("lower-south-island", "auckland-northland").replace("Cerulean", "Ngā Taonga")
    for region in ("Auckland & Northland", "Auckland and Northland"):
        invoke(0, auckland, "--region", region, "--query", "nga taonga")
    online = PAGE.replace("lower-south-island", "online")
    args = ["--show", "cerulean-astor-bristed"]
    prefix = F["detail"].split("<p ")[0]
    suffix = ('<br><br>ONLINE EXHIBITION<br><a href="https://www.gallery.example/show">gallery.example</a>'
              '</p><p>WORDS: supplied</p></div></html>')
    dated = prefix + "<p>GROUP SHOW<br><em>Another title</em><br>8 December 2026 – ONGOING" + suffix
    row, = invoke(0, online, *args, detail=dated)["results"]
    assert row["exhibition_title"] == "Another title" and row["dates"] == "8 December 2026 – ONGOING"
    assert row["venue_lines"] == ["ONLINE EXHIBITION", "gallery.example"]
    undated = prefix + "<p><em><em>Cerulean</em></em>" + suffix.replace("ONLINE EXHIBITION", "ASTOR BRISTED")
    row, = invoke(0, online, *args, detail=undated)["results"]
    assert row["dates"] is None and row["exhibition_title"] == "Cerulean"
    with patch.object(cli, "read", side_effect=[(online, "index"), (undated, "listing")]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
    assert "\nCerulean\nDates not listed in footer | ASTOR BRISTED" in out.getvalue()
    invoke(6, PAGE, *args, detail=undated)
    invoke(6, online, *args, detail=undated.replace("gallery.example", "Unknown"))
    invoke(6, online, *args, detail=undated.replace("ASTOR BRISTED", "Unknown date"))
    invoke(6, online, *args, detail=undated.replace("<em>Cerulean", "<em>Other"))
    invoke(6, online, *args, detail=dated.replace("ONGOING", "TBC"))
    for link in ('class="label"', 'href=""', 'href="https://other.example/"'):
        invoke(6, online, *args, detail=undated.replace('href="https://www.gallery.example/show"', link))
    split = undated.replace("<em>Cerulean", "<em>Cerulean Astor").replace("ASTOR BRISTED", "BRISTED")
    invoke(6, online, *args, detail=split)


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_extra_heading()
    check_labels_and_online()
    old = invoke(0, PAGE.replace("2026-", "2001-"))
    assert old["meta"]["latest_data"].startswith("2001") and "ended" in old["meta"]["warning"]
    invoke(2, PAGE, "--region", "south")
    invoke(2, PAGE, "--show", "../terms")
    invoke(2, PAGE, "--query", "absent")
    invoke(2, PAGE, "--query", " ")
    invoke(2, PAGE, "--page", "2")
    for bad in ("", PAGE[:-8], PAGE.replace("region-", "location-"), PAGE.replace("href=", "title="),
                PAGE.replace("2026-", "date-"), PAGE.replace(F["card"], F["card"] * 2)):
        invoke(6, bad)
    for part in ["article-footnotes", "Cerulean", "2027", "</div>"]:
        invoke(6, PAGE, "--show", "cerulean-astor-bristed", detail=F["detail"].replace(part, ""))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


def check_empty():
    from contextlib import redirect_stderr
    mixed = PAGE.replace(F["card"], F["card"] + '</div>' + F["card"].replace("href=", "title="))
    for flags in (["--json"], []):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(mixed.encode(), "text/html", cli.URL)),
              redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err):
            assert cli.main(["--query", "missing", *flags]) == 6
            assert "skipped" in (out if flags else err).getvalue()
    invoke(6, mixed, "--region", "unknown")
    invoke(6, F["grid"] + "</html>")


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
