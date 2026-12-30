#!/usr/bin/env python3
"""Offline synthetic directory, hours and sitemap tests."""
from datetime import datetime
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def directory(records):
    items = []
    for i, (name, area, stall) in enumerate(records):
        key = f"MENU_SECTION0_ITEM{i}"
        items.append(f'<h4 data-aid="{key}_TITLE">{name}</h4><div data-aid="{key}_PRICE">{area}</div>'
                     f'<div data-aid="{key}_DESC"><p><b>Stall Number</b>: {stall}</p>'
                     '<p>Contact: omitted</p></div>')
    return '<html>' + ''.join(items) + '<div data-aid="MENU_SECTION_FOOTNOTE_RENDERED"></div></html>'


def notice(i, title, lines):
    body = "".join(f"<p>{line}</p>" for line in lines)
    return (f'<h4 data-aid="CONTENT_HEADLINE{i}_RENDERED">{title}</h4>'
            f'<div data-aid="CONTENT_DESCRIPTION{i}_RENDERED">{body}</div>')


def check_pages():
    site = ("<urlset>" + "".join(f"<url><loc>{url}</loc><lastmod>2026-02-01</lastmod></url>"
                                for url in cli.URLS.values()) + "</urlset>")
    shops = directory(SAMPLE["traders"])
    hours = ("<html>" + notice(1, "Opening Hours", SAMPLE["regular"])
             + notice(2, "2026 Public Holidays &amp; Extra Trading Days", SAMPLE["holiday"]) + "</html>")

    def run(*args, body=shops, index=site, fault=None):
        with patch.object(cli, "datetime", wraps=datetime) as dt, patch.object(
                cli, "get", side_effect=fault or [index, body]):
            dt.now.return_value = datetime(2026, 12, 23, tzinfo=cli.AWST)
            return cli.run([*args, "--json"])

    url = cli.URLS["hours"]
    body = hours
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url.replace("%26", "&") + "/")):
        assert cli.get(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URLS["traders"])):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.get(url)

    blank = directory([])
    for marker in ("Unavailable", "<a rel='next'></a>"):
        assert run("traders", body=blank.replace("<html>", "<html>" + marker))["error"]["code"] == 6
    assert run("traders", body=blank)["error"]["code"] == 6
    data = run("traders", "--area", "yard")
    assert [r["stall"] for r in data["results"]] == ["Y15A", "Y15A"]
    assert "Contact" not in json.dumps(data) and "over 90 days" in data["meta"]["note"]
    assert run("traders", "--name", "SAMP")["results"][0]["stall"] == "4, 5 & 7"
    named = shops.replace("Test Foods", "The Hidden Bakery")
    assert run("traders", "--name", "hidden", body=named)["results"][0]["name"] == "The Hidden Bakery"
    notes = run("hours", body=hours)
    assert notes["results"][1]["notices"] == SAMPLE["holiday"]
    many = directory(SAMPLE["traders"] * 9)
    assert run("traders", body=many)["meta"]["next_page"] == 2
    end = run("traders", "--page", "2", body=many)
    assert end["meta"]["returned"] == 2 and end["meta"]["paging_finished"]
    for args in (("--area", "unknown"), ("--name", " "), ("--name", "absent"), ("--page", "2")):
        assert run("traders", *args)["error"]["code"] == 2
    for bad in ("", shops[:-7], shops.replace("ITEM1", "ITEM3"), shops.replace("PRICE", "Other"),
                shops.replace("Stall Number", "Phone"), shops.replace("MENU_SECTION_FOOTNOTE", "Other"),
                shops.replace("<html>", "<html>Service unavailable"),
                shops.replace("<html>", "<html>Stall Number: 5")):
        assert run("traders", body=bad)["error"]["code"] == 6
    for bad in (shops.replace("Yard", "Unknown", 1), shops.replace("Stall Number", "Phone", 1),
                shops.replace("Y15A", "<del>Y15A</del>", 1), shops.replace("Y15A", "Y15A Phone", 1),
                shops.replace("Y15A", "\ufffd", 1), shops.replace("ITEM0_PRICE", "ITEM0_OTHER"),
                shops.replace("ITEM0_DESC", "ITEM0_OTHER"), shops.replace("Y15A", "Unavailable", 1),
                shops.replace("<div ", "<div hidden ", 1),
                shops.replace("<html>", '<html><div data-aid="MENU_SECTION0_ITEM0_PRICE">Yard</div>')):
        partial = run("traders", body=bad)
        meta = partial["meta"]
        assert meta["directory_total"] == 3 and meta["matches"] == 2 and meta["partial"]
        assert meta["skipped_count"] == 1 and "Test Foods" in meta["skipped"][0]
        assert [r["name"] for r in partial["results"]] == ["Example Fruit", "Sample"]
        assert "Phone" not in json.dumps(partial) and "Contact" not in json.dumps(partial)
        for args in (("--name", "Test Foods"), ("--page", "2")):
            miss = run("traders", *args, body=bad)
            assert miss["error"]["code"] == 6 and miss["meta"]["skipped_count"] == 1
    unnamed = run("traders", body=shops.replace("ITEM0_TITLE", "ITEM0_OTHER"))
    assert "item 0" in unnamed["meta"]["skipped"][0]
    broken = run("traders", body=shops.replace("</h4>", "", 1))
    assert "Contact" not in json.dumps(broken)
    assert [r["name"] for r in broken["results"]] == ["Example Fruit", "Sample"]
    for bad in (shops.replace('ITEM0_DESC">', 'ITEM0_DESC" hidden><p>Old</p>'),
                shops.replace("<p>Contact", "<p>Stall unavailable</p><p>Contact", 1),
                shops.replace("<p><b>", '<p aria-hidden="true"><b>', 1)):
        partial = run("traders", body=bad)
        assert partial["meta"]["skipped_count"] == 1
        assert [r["name"] for r in partial["results"]] == ["Example Fruit", "Sample"]
    assert run("traders", "--stall", "y15a")["meta"]["matches"] == 2
    for code in ("4", "5", "7"):
        assert run("traders", "--stall", code)["results"][0]["stall"] == "4, 5 & 7"
    extra = directory([("A", "Hall", "9-2"), ("B", "Hall", "9"), ("C", "Yard", "Y15"),
                       ("D", "Market Lane", "Market Lane Saturday &amp; Sunday")])
    assert run("traders", "--stall", "9–2", "--area", "Hāll", body=extra)["results"] == [
        {"name": "A", "area": "Hall", "stall": "9-2"}]
    assert run("traders", "--stall", "9", body=extra)["meta"]["matches"] == 1
    dash = extra.replace("9-2", "9–2")
    assert run("traders", "--stall", "9-2", body=dash)["results"][0]["stall"] == "9–2"
    assert run("traders", "--area", "Market Lane", body=extra)["results"][0]["name"] == "D"
    for code in ("Y15", " ", "Y15A Phone"):
        assert run("traders", "--stall", code)["error"]["code"] == 2
    damaged = hours.replace("CLOSED", "<s>CLOSED</s>").replace(
        "</html>", notice(3, "2027 Public Holidays &amp; Extra Trading Days", ["Test Day - OPEN"]) + "</html>")
    partial = run("hours", body=damaged)
    assert partial["meta"]["skipped_count"] == 1 and "2026" in partial["meta"]["skipped"][0]
    assert partial["results"][1]["notices"] == ["Test Day - OPEN"] and len(partial["results"]) == 2
    past = run("hours", body=damaged.replace("2027", "2025").replace("2026", "2024"))
    assert past["meta"]["partial"] and "have passed" in past["meta"]["note"]
    assert run("hours", body=damaged.replace("2027", "2026"))["error"]["code"] == 6
    hidden = damaged.replace("<s>CLOSED</s>", "CLOSED").replace('HEADLINE2_RENDERED">', 'HEADLINE2_RENDERED" hidden>')
    assert run("hours", body=hidden)["error"]["code"] == 6
    expired = run("hours", body=hours.replace("2026", "2024"))
    assert expired["results"][0]["heading"] == "Opening Hours" and "have passed" in expired["meta"]["note"]
    for bad in (hours.replace("Hall", "Other"), hours.replace("CLOSED", "?"),
                hours.replace("CLOSED", "<s>CLOSED</s>"), hours.replace("</html>", '<a rel="next">Next</a></html>')):
        assert run("hours", body=bad)["error"]["code"] == 6
    for index in ("", site.replace("2026", "2028"), site.replace("lastmod", "unknown")):
        assert run("traders", index=index)["error"]["code"] == 6
    assert run("hours", fault=cli.nzfetch.FetchError("reset"))["error"]["code"] == 5
    assert run("hours", fault=cli.nzfetch.Blocked("challenge"))["error"]["code"] == 4
    limited = run("hours", fault=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["code"] == 4 and limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    from contract_test import run_contract_test
    check_pages()
    raise SystemExit(run_contract_test(ROOT))
