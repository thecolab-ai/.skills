#!/usr/bin/env python3
"""Exercise finder completeness and fail-closed paths offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, LIST, fixtures
from contract_test import audit_skill


def check(code=0, args=(), page=LIST, final=cli.URL):
    out = io.StringIO()
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    fixtures()
    assert check()["meta"]["paging_complete"]
    owner, = check(args=["--period", "monthly"])["results"]
    assert owner["rent_nzd"] == "300.00" and owner["listing_url"].endswith("/2")
    check(6, args=["--amenity", "Gate"])
    check(2, args=["--amenity", "Gate", "--period", "monthly"])
    check(6, final=cli.BASE + "/")
    check(6, final=cli.BASE + "/?view=map")
    check(final=cli.BASE + "?view=list")
    for args in (["--query", ""], ["--query", "unknown"], ["--period", "hourly"], ["--amenity", "Lifts"]):
        check(2, args)
    for old, new in (("2 found", "3 found"), ("2 found", "0 found"), ("/car-park/1", "/car-park/2"),
                     ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
        check(6, page=LIST.replace(old, new))
    for old, new in (("2 available", "6 available"), ("$45.50", ""), ("$45.50", "<del>$45.50</del>"), ("weekly", "daily"),
                     ("+1 more", "more"), ("CCTV", "Lift"), ("View Details", "Enquire"),
                     (' href="/car-park/1">', ' href="/wrong">')):
        damaged = LIST.replace(old, new)
        partial = check(page=damaged)
        assert partial["results"] == [owner] and partial["meta"]["skipped"] == ["1"]
        assert check(6, ["--period", "weekly"], damaged)["meta"]["skipped_count"] == 1
    assert check(page=LIST.replace("Private listing", "Reserved"))["meta"]["skipped"] == ["2"]
    check(6, page=LIST.replace("/car-park/1", "/car-park/2", 1))
    normal = LIST.replace("Sample Mall", "8 King’s St.").replace("CCTV", "EV charger")
    row, = check(args=["--query", "king's street example", "--amenity", "EV–chārger",
                       "--period", "WEEKLY"], page=normal)["results"]
    assert row["listed_amenities"] == ["Covered", "EV charger"]
    check(4, page=cli.nzfetch.Blocked("403"))
    limited = check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))
    check(6, page=cli.nzfetch.UnexpectedReply("404"))
    check(6, page=LIST.replace("<p>Other", "<h2>Unaccounted ad</h2><p>Other"))


def check_empty():
    import re
    empty = re.sub(r'<div data-href=.*?</div></div>\s*<p>Other', '</div><p>Other', LIST, flags=re.S)
    empty = empty.replace("2 found", "0 found").replace("1 car parks", "0 car parks")
    doc = check(0, ["--query", "Queen"], page=empty)
    assert not doc["results"] and "No ads listed" in doc["meta"]["notice"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No ads listed" in out.getvalue()
    for bad in (LIST.replace("data-href", "old"), empty.replace("0 car parks", "1 car parks"),
                empty.replace("</div>", "Unable to load</div>"), empty.replace("</div>", "<a rel='next'></a></div>")):
        check(6, page=bad)


if __name__ == "__main__":
    check_empty()
    cards = ('<strong>2 car parks</strong><div class="finder-list">'
             '<article data-park="4"><h2><a href="/car-park/4">Te Āro</a></h2>'
             '<p>$60<span> a week</span></p><p>3 available</p><p>☀ Uncovered</p></article>'
             '<article data-park="5"><h2><a href="/car-park/5">Queen</a></h2>'
             '<p>$390 a month</p><p>Private listing</p></article></div>'
             '<h2>Car parks by suburb</h2>1 car parks listed across 1 centre</html>')
    check(6, ["--query", "Queen"], cards.replace("$390", "unknown"))
    check(6, ["--query", "Queen"], cards.replace("$390", "<s>$390</s>"))
    blank = cards.split("<article")[0] + "</div><h2>" + cards.split("<h2>")[-1]
    zero = blank.replace("2 car parks", "0 car parks").replace("1 car parks", "0 car parks")
    assert check(page=zero)["results"] == []
    check(6, page=zero.replace("</div>", '<a href="/car-park/4">Queen</a></div>'))
    first, second = check(page=cards)["results"]
    updated = cards.replace("1 car parks listed across 1 centre", "")
    updated = updated.replace(
        "<p>3 available", "<p>or from $3 an hour</p><p>3 available", 1)
    current = check(page=updated)
    assert current["meta"]["footer_parks"] is None and current["results"] == [first, second]
    check(6, page=updated.replace("<div", "<p>Car park listings are temporarily unavailable.</p><div", 1))
    check(6, page=zero.replace("0 car parks listed across 1 centre", ""))
    assert first["advertised_available"] == 3 and first["advertised_spaces"] is None
    assert second["owner_ad"] and second["period"] == "monthly" and second["rent_nzd"] == "390"
    assert check(page=cards.replace("Queen", "Que\ufffden"))["meta"]["skipped"] == ["5"]
    assert check(page=LIST.replace("Sample Mall", "Mall\ufffd", 1))["meta"]["skipped"] == ["1"]
    assert check(page=cards.replace('data-park="4"', 'data-park="x"'))["meta"]["skipped"] == ["card 1"]
    assert check(page=cards.replace('href="/car-park/5"', 'href="/wrong"'))["meta"]["skipped"] == ["5"]
    assert check(args=["--amenity", "“uncovered”"], page=cards)["results"] == [first]
    partial = check(args=["--query", "te-aro"], page=cards.replace("$390", "unknown"))
    assert partial["results"] == [first] and "Skipped 1 unreadable ads by ID: 5" in partial["meta"]["notice"]
    check(6, page=cards.replace("2 car parks", "3 car parks"))
    orphan = '<h2><a href="/car-park/6">Extra park</a></h2>'
    check(6, page=cards.replace("</div>", orphan + "</div>"))
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    main()
    print("[PASS] published counts, unknowns, incomplete list, price periods and network failures")
