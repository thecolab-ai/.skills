#!/usr/bin/env python3
"""Offline catalogue lookup, pricing labels and coverage."""
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch
import io
import json

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/catalogue.html").read_text(encoding="utf-8")
ARGS = ("--sale", "1979", "--query", "topaz")
INDEX = """<html><main>
<a class="nav-link active" role="presentation" href="/previous-auctions">Previous Auctions</a>
<div class="card auction-card mb-3">
<h2 class="card-title">Festive Affordable Jewels</h2>
<h3 class="card-subtitle text-muted mb-2">Friday, 27 November - Thursday, 10 December 2026</h3>
<a class="btn btn-dark" href="/1979">Auction Details</a></div>
</main></html>"""


def run(code=0, args=ARGS, page=PAGE, error=None):
    with patch.object(cli, "read_source", return_value=page, side_effect=error), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    assert run(args=[], page=INDEX)["results"][0]["sale_id"] == "1979"
    data = run()
    a, b = data["results"]
    assert a["lot"] == "0001" and a["estimate"] == "Estimate: $150 - $300"
    assert a["realised"] == "Realised: $340 + premium" and a["closed_bid"] is None
    assert b["estimate"] is None and b["realised"] == "Realised: $95 + premium"
    assert data["meta"]["total"] == 2 and not data["meta"]["partial"]
    price = '<div class="card-footer realised">Realised: $340 <small>&#x2B; premium</small></div>'
    timed = ('<div class="card-footer timed-info"><div class="bid"><strong>Closed: $90</strong>'
             '<small>(11 bids, reserve met)</small></div><span>This lot is now closed</span></div>')
    for replacement in (timed, "", timed.replace("Closed:", "Current Bid:")):
        row = run(page=PAGE.replace(price, replacement))["results"][0]
        assert row["realised"] is None
        assert row["closed_bid"] == ("Closed: $90 (11 bids, reserve met)" if replacement == timed else None)
    for bad in ("$,", "$9�", "$9,00", "$,950", "$3,400,12", "$4.0"):
        for changed in (PAGE.replace("$340", bad), PAGE.replace("$150", bad),
                        PAGE.replace(price, timed.replace("$90", bad))):
            partial = run(page=changed)
            assert partial["results"] == [b] and partial["meta"]["partial"]
            assert partial["meta"]["skipped_count"] == 1
            assert partial["meta"]["skipped"][0]["ids"] == ["0001"]
    assert run(page=PAGE.replace("$340", "$3,400"))["results"][0]["realised"] == "Realised: $3,400 + premium"
    assert run(page=PAGE.replace(price, timed.replace("Closed: $90", "Closed").replace(
        "11 bids, reserve met", "0 bids, reserve not met")))["results"][0]["closed_bid"] == "Closed (0 bids, reserve not met)"
    live = PAGE.replace("<br /><small", " <small").replace("0186", "0221C")
    assert run(page=live)["results"][1]["lot"] == "0221C"
    damaged = run(page=PAGE.replace('id="0001"', 'id="0002"'))
    assert damaged["meta"]["partial"] and damaged["meta"]["skipped_count"] == 1 and damaged["results"] == [b]
    last = PAGE.replace("<span>2 Lots</span>", "Page 2 of 2").replace("</main>", "Page 2 of 2</main>")
    assert run(args=(*ARGS, "--page", "2"), page=last)["meta"]["paging_complete"]
    run(2, page=last)
    run(6, page=last.replace("2 of 2", "1 of 2"))
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    run(6, args=("--sale", "1979", "--query", "zzqxxvzz"),
        page=empty.replace("<h4>", "<!--<h4>").replace("</h4>", "</h4>-->"))
    run(6, args=[], page=INDEX.split("<div")[0] + "</main></html>")
    for args in (["--sale", "ABC"], ["--query", "x"], ["--sale", "1", "--query", ""], ["--page", "0"]):
        run(2, args=args)
    for page in ("", PAGE[:-10], PAGE.replace("1979", "1950"), PAGE.replace("topaz", "other"),
                 PAGE.replace("2 Lots", "3 Lots"), PAGE.replace("0186", "0001"), PAGE.replace("premium", "")):
        run(6, page=page)
    run(6, args=[], page=INDEX.replace("</main>", '<a rel="next">Next</a></main>'))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ("--sale", "1979", "--query", "zzqxxvzz")
    for symbol in ("-", "’"):
        assert run(args=(*args[:-1], symbol), page=empty.replace("zzqxxvzz", symbol))["meta"]["total"] == 0
    for page, options in ((empty, args), (PAGE, ARGS)):
        run(6, args=options, page="<link rel='next' href='?page=2'>" + page)
    browse = empty.replace("zzqxxvzz", "")
    assert run(args=("--sale", "1979"), page=browse)["meta"]["total"] == 0
    run(6, args=("--sale", "1979"), page=browse.replace("No Lots Found", "Unavailable"))
    run(6, args=args, page=empty.replace("<main", "<template><main").replace("</main>", "</main></template>"))
    run(6, args=args, page=empty.replace("<main", '<p role="alert">Search service unavailable</p><main'))
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "read_source", return_value=empty), redirect_stdout(out), redirect_stderr(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No lots listed" in out.getvalue()
    for extra in ("Unable to load", "<a rel='next' href='?page=2'>Next</a>"):
        bad = empty.replace("</main>", extra + "</main>")
        with patch.object(cli, "read_source", return_value=bad), redirect_stdout(io.StringIO()):
            assert cli.main([*args, "--json"]) == 6


def check_local():
    index = INDEX.replace("Festive Affordable Jewels", "Māori and Oceanic Art")
    for kind in ("Timed Auction", "Live Auction"):
        badge = f'<span class="badge bg-secondary">{kind}</span>'
        sale, = run(args=["--contains", "maori"], page=index.replace("<h2", badge + "<h2"))["results"]
        assert sale["auction_type"] == kind and sale["title"].startswith("Māori")
    page = PAGE.replace("topaz", "").replace("9ct Single", "Māori–Maker’s")
    args = ("--sale", "1979", "--contains", "Maori-Maker's")
    result = run(args=args, page=page)
    row, = result["results"]
    assert row["lot"] == "0001" and row["description"].startswith("Māori–Maker’s")
    meta = result["meta"]
    assert meta["returned"] == 1 and meta["total"] == meta["page_entries"] == 2
    assert "text=&page=1" in meta["source_url"] and meta["contains"] == args[-1]
    run(2, args=args[:-1] + (" ’ ",))
    run(2, args=ARGS[:-1] + ("  ",))
    run(2, args=ARGS + ("--contains", "ring"))
    assert "macrons" in run()["meta"]["notice"]
    run(2, args=args, page=PAGE.replace("topaz", ""))
    damaged = run(6, args=args, page=page.replace("$340", "$?"))
    assert damaged["meta"]["skipped"][0]["ids"] == ["0001"]
    marker = '<div class="col mb-4">'
    header, first, _ = page.split(marker)
    grid = "".join(marker + first.replace("0001", f"{i:04d}") for i in range(1, 101))
    multi = header.replace("<span>2 Lots</span>", "Page 1 of 2")
    multi += grid + "</div>Page 1 of 2</main></html>"
    miss = run(2, args=args[:-1] + ("unknown",), page=multi)
    assert miss["meta"]["next_page"] == 2 and "--page 2" in miss["error"]["message"]
    unreadable = run(6, args=args, page=multi.replace("$340", "$?"))
    assert unreadable["meta"]["next_page"] == 2 and unreadable["meta"]["skipped_count"] == 100
    assert unreadable["meta"]["skipped"][-1]["ids"] == ["0100"]
    price = '<div class="card-footer realised">Realised: $340 <small>&#x2B; premium</small></div>'
    for zone in ("NZST", "NZDT"):
        label = f"9 Dec 12:42 pm ({zone})"
        timed = ('<div class="card-footer timed-info" data-extra="a"><div class="bid">Starting Bid: $50</div>'
                 f'<div class="closing"><span>Closes in 1 day</span><small>{label}</small></div></div>')
        lot = run(page=PAGE.replace(price, timed))["results"][0]
        assert lot["closing_label"] == label and "$50" not in str(lot)
        with patch.object(cli, "read_source", return_value=PAGE.replace(price, timed)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(ARGS) == 0
        assert label in out.getvalue() and "$50" not in out.getvalue()


def check_redirects():
    empty = (ROOT / "tests/fixtures/empty.html").read_bytes()
    base = cli.BASE + "/1979/catalogue"
    for query, code in (("?page=1&text=zzqxxvzz", 0), ("?page=1", 6), ("?text=zzqxxvzz&page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "text/html", base + query)):
            doc = cli.lookup(["--sale", "1979", "--query", "zzqxxvzz"])
            assert doc.get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_local()
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
