#!/usr/bin/env python3
"""Replay the council's paging markup and listing field combinations."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
AD = (ROOT / "tests/fixtures/ad.html").read_text(encoding="utf-8")
RENT = '<div class="m-pricevalue"><span class="nzd">NZ$123</span> <span class="rentaltype">/ Month</span></div>'
SALE = '<div class="m-pricevalue"><span class="nzd">NZ$1250</span></div>'
BOTH = AD.replace("901", "902").replace("id=98", "id=99").replace("page=1", "page=2").replace(
    "<div>Sale by Negiotiation</div>", SALE).replace("/ Month", "/ Week")


def page(number, item):
    link = (f'<li class="page-item PagedList-skipToNext"><a href="{cli.SOURCE_URL}?&amp;page=2#mooringheader">&gt;</a></li>'
            if number == 1 else '<li class="page-item PagedList-skipToNext disabled"><a>&gt;</a></li>')
    pager = (f'Showing {number} to {number} of 2<li class="page-item active"><a title="Page">{number}</a></li>' + link)
    return f'<div class="showing">{cli.SCOPE}</div>{pager}{item}{pager}</html>'


FIRST, LAST = page(1, AD), page(2, BOTH)


def offline(*args, pages=(FIRST, LAST)):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages):
        return cli.lookup([*args, "--json"])


def fixtures():
    empty = page(1, "").replace("Showing 1 to 1 of 2", "Showing 0 to 0 of 0")
    empty = empty.replace(f'<li class="page-item PagedList-skipToNext"><a href="{cli.SOURCE_URL}?&amp;page=2#mooringheader">',
                          '<li class="page-item PagedList-skipToNext disabled"><a>')
    doc = offline(pages=(empty,))
    assert doc["results"] == [] and doc["error"]["code"] == 6 and "cannot be confirmed" in doc["error"]["message"]
    for damage in ("<p>Unable to load results.</p>", "</tr>", "<a href=", "<a rel='next' href='?page=2'>More</a>"):
        assert offline(pages=(empty.replace("</html>", damage + "</html>"),))["error"]["code"] == 6, damage
    assert offline(pages=("<template>" + empty.replace("</html>", "</template></html>"),))["error"]["code"] == 6
    last = LAST.replace("</html>", "<a class='next' href='?&amp;page=3'>&gt;</a></html>")
    assert offline(pages=(FIRST, last))["error"]["code"] == 6
    response = offline("--location", "To’tara", "--offer", "sale")
    meta = response["meta"]
    assert meta["data_date"] is None and meta["pages"] == 2 and meta["paging_complete"]
    assert meta["total"] == meta["returned"] == 2
    first, last = response["results"]
    assert first["sale"] == "Sale by Negiotiation" and first["rent"] == "NZ$123 / Month"
    assert last["sale"] == "NZ$1250" and last["rent"] == "NZ$123 / Week"
    assert last["page"] == 2 and last["number"] == "902" and last["listing_id"] == "99"
    assert offline("--number", "902")["results"] == [last]
    rent = AD.replace("For Sale and Rent", "For Rent").replace("<div>Sale by Negiotiation</div>", "")
    sale = BOTH.replace("For Sale and Rent", "For Sale").replace(RENT.replace("Month", "Week"), "")
    rows = offline("--offer", "rent", pages=(page(1, rent), page(2, sale)))["results"]
    assert len(rows) == 1 and rows[0]["sale"] is None


def hostile():
    for k, v in (("--location", "\u0304"), ("--location", "Unknown"), ("--offer", "buy"),
                 ("--number", "99999"), ("--number", "")):
        assert offline(k, v)["error"]["code"] == 2
    for bad in (LAST[:-8], FIRST, "blocked", LAST.replace("of 2", "of 3"), LAST.replace("id=99", "id=98"),
                LAST.replace("Tōtara", "Changed", 1), LAST.replace("Vessel:", "Cost:"),
                LAST.replace("All Locations", "One Harbour"), LAST.replace("/ Week", ""),
                LAST.replace("NZ$123", ""), LAST.replace("NZ$1250", "NZ$0"), LAST.replace(BOTH, "")):
        result = offline(pages=(FIRST, bad))
        assert not result["results"] and result["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        result = offline(pages=(FIRST, exc))
        assert result["error"]["code"] == code and not result["results"]
        assert result["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
