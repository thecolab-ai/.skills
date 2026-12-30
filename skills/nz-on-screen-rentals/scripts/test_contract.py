#!/usr/bin/env python3
"""Check rental rails, title and genre filters, optional fields and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/catalogue.html").read_text(encoding="utf-8")


def offline(*args, page=PAGE):
    with patch.object(cli, "fetch_page", return_value=page):
        return cli.lookup([*args, "--json"])


def fixtures():
    data = offline()
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == len(data["results"]) == 5
    assert meta["partial"] and meta["skipped_count"] == 0 and meta["paging_complete"]
    assert meta["currency"] is None and meta["data_date"] is None
    assert meta["unknown"] == [dict(title="Fruit", fields=["runtime", "price_display"])]
    assert data["results"][0]["title"] == "Apple & Pear" and data["results"][-1]["runtime"] == "2h 4m"
    fruit, = offline("--genre", "maori")["results"]
    assert fruit["price_display"] is None and fruit["runtime"] is None and fruit["year"] == "2015"
    filtered = offline("--title", "KOWHAI", "--genre", "drama")
    assert filtered["results"][0]["price_display"] == "$0.00" and not filtered["meta"]["partial"]
    assert len(offline("--genre", "Drama")["results"]) == 3


def hostile():
    for args in (["--title", ""], ["--title", "\u0304"], ["--genre", "doc"], ["--page", "2"],
                 ["--genre", "Drama", "--title", "Fruit"], ["--title", "nowhere"]):
        assert offline(*args)["error"]["code"] == 2
    for bad in ("", PAGE[:-10], PAGE.replace("U - Z", "U - Y"), PAGE.replace("Australia", "Canada"),
                PAGE.replace("<main>", '<main><a rel="next">'), PAGE.replace("slide", "image", 1)):
        assert offline(page=bad)["error"]["code"] == 6
    for bad in (PAGE.replace("Apple &amp; Pear", ""), PAGE.replace("videos/apple", "../other"),
                PAGE.replace("font-medium", "changed", 1)):
        meta = offline(page=bad)["meta"]
        assert meta["partial"] and meta["returned"] == 4 and meta["skipped"] == ["TITLES A - E card 1"]
    for change in ("<del>$4.99</del>", "unlisted"):
        result = offline("--title", "apple", page=PAGE.replace("$4.99", change))
        assert result["meta"]["partial"] and result["results"][0]["price_display"] is None
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli, "fetch_page", side_effect=exc):
            result = cli.lookup([])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


def damaged_link():
    link = '<a href="https://www.nzonscreen.com/videos/apple-2001/">'
    detached = PAGE.replace("</a>", "", 1).replace(link, link.replace("apple", "other") + "</a>")
    for bad in (PAGE.replace(link, "<a>"), PAGE.replace(link, ""), PAGE.replace("</a>", "", 1), detached):
        data = offline(page=bad)
        meta = data["meta"]
        assert len(data["results"]) == 4 and meta["partial"] and meta["total"] == 5
        assert meta["skipped_count"] == 1 and meta["skipped"] == ["TITLES A - E card 1"]
        assert meta["skipped_titles"] == ["Apple & Pear"]
        miss = offline("--title", "Apple", page=bad)
        assert miss["error"]["code"] == 6
        assert "Skipped 1 TITLES A - E card 1 (Apple & Pear)" in miss["error"]["message"]
    assert offline(page=PAGE.replace("Apple &amp; Pear", ""))["meta"]["skipped_titles"] == [None]
    # An unmarked listing before the first slide is a section change.
    extra = PAGE.replace('<div role="group"', link + '</a><div role="group"')
    assert offline(page=extra)["error"]["code"] == 6
    merged = PAGE.replace(link, link + '<div class="font-medium">Other title</div></a>' + link)
    assert offline(page=merged)["error"]["code"] == 6
    # A missing second slide marker and an unreadable title must not silently reduce the total.
    unmarked = PAGE.replace(link, link.replace("apple", "other") + "<div>Other</div></a>" + link)
    assert offline(page=unmarked)["error"]["code"] == 6
    broken = PAGE.encode().replace(b"Apple &amp; Pear", b"Ap\xffle")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken, "text/html", cli.SOURCE_URL)):
        data = cli.lookup([])
    assert len(data["results"]) == 4 and data["meta"]["skipped_titles"] == [None]


def check_empty():
    import re

    pattern = r"(<h2[^>]*>TITLES [^<]+</h2>).*?(?=<h2|<footer)"
    empty = re.sub(pattern, r"\1", PAGE, flags=re.S)
    data = offline(page=empty)
    assert "error" not in data and data["results"] == [] and data["meta"]["total"] == 0
    with patch.object(cli, "fetch_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No films listed" in out.getvalue()
    for extra in ("<a rel='alternate next'>More</a>", '<a href="/videos/apple">Apple</a>', "Unavailable"):
        assert offline(page=empty.replace("<main>", "<main>" + extra))["error"]["code"] == 6
    hidden = PAGE.replace("<main>", "Unavailable<!--<main>").replace("</main>", "</main>-->")
    assert offline(page=hidden)["error"]["code"] == 6
    missing = re.sub(pattern, r"\1", PAGE, count=1, flags=re.S)
    mixed = offline(page=missing)
    assert len(mixed["results"]) == 4 and mixed["meta"]["partial"] and "TITLES A - E" in mixed["meta"]["note"]
    assert offline("--title", "Apple", page=missing)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.SOURCE_URL + "other")):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.SOURCE_URL.rstrip("/"))):
        assert len(cli.lookup([])["results"]) == 5
    assert offline("--title", "Apple", page=PAGE.replace("Apple &amp; Pear", ""))["error"]["code"] == 6
    assert offline(page=empty.replace("<footer>", "Unable to load<footer>"))["error"]["code"] == 6

if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    report = audit_skill(ROOT)
    fixtures()
    hostile()
    damaged_link()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
