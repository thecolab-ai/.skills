#!/usr/bin/env python3
"""Test sale prices, dates and paging without live requests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ARGS = ["search", "Auckland City", "--page", "2"]
URL = cli.SITE + "/auctions/epsom/example"
DETAIL = ["detail", URL]
PAGE = FIX["search"] + FIX["card"] + FIX["footer"]


def check(reply, code=0, args=ARGS, final=None):
    out = io.StringIO()
    def fetch(url, **kwargs):
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.SITE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    check(PAGE, 6, final=cli.BASE + "?q=Auckland+City")
    check(PAGE, 6, final=cli.BASE + "?page=2")
    check(PAGE, 6, final=cli.SITE + "/?page=2&q=Auckland+City")
    check(PAGE, final=cli.BASE + "?page=2&q=Auckland%20City")
    check(PAGE, final=cli.SITE + "/?q=Auckland+City&outcome=sold&page=2#properties")
    data = check(PAGE)
    row, = data["results"]
    assert row["sold_nzd"] == 1680000 and row["agency"] == "Barfoot & Thompson"
    assert row["auction_date"] is None and row["auction_date_label"] == "Tue, 22 Dec"
    assert row["url"] == URL
    meta = data["meta"]
    assert meta["source_url"] == cli.BASE + "?q=Auckland+City&page=2"
    assert meta["total"] == 25 and meta["paging_complete"] and not meta["complete"]
    detail = check(FIX["detail"], args=DETAIL)
    assert detail["meta"]["latest_data"] == "2026-12-22"
    assert detail["results"][0]["sold_nzd"] == row["sold_nzd"]
    assert detail["results"][0]["bid_summary"] == "28 bids recorded · opened at $1,000,000"
    damaged = FIX["detail"].replace("$1,000,000", "$1,,000")
    sale, = check(damaged, args=DETAIL)["results"]
    assert "bid_summary" not in sale and sale["sold_nzd"] == 1680000
    single = FIX["detail"].replace("28 bids recorded · opened at $1,000,000", "1 bid recorded")
    assert check(single, args=DETAIL)["results"][0]["bid_summary"] == "1 bid recorded"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(single.encode(), "text/html", URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(DETAIL) == 0
    assert "1 bid recorded" in out.getvalue() and "Sold NZD 1,680,000" in out.getvalue()
    badge = PAGE.replace("$1,680,000</b>", "$600,000</b><small>3% over CV</small>")
    assert check(badge)["results"][0]["sold_nzd"] == 600000
    hidden = PAGE.replace("<b>$1,680,000</b>", '<span class="pc-none">—</span>')
    hidden = hidden.replace(
        "</span></a>", '</span><span class="pc-num pc-cv"><span class="pc-lbl">CV</span><b>$1,675,000</b></span></a>')
    assert check(hidden)["results"][0]["sold_nzd"] is None
    private = FIX["detail"].replace("$1,680,000", "No bid log", 1).replace("$1,680,000", "—")
    undisclosed = check(private, args=DETAIL)["results"][0]
    assert undisclosed["sold_nzd"] is None and "bid_summary" not in undisclosed
    check(private.replace("—", "$1,680,000"), 6, DETAIL)
    check(private.replace("No bid log", "unknown"), 6, DETAIL)
    first = FIX["search"].replace("<small>Page 2 of 2</small>", "")
    first += "".join(FIX["card"].replace("example", f"example-{i}") for i in range(24))
    first += '<a rel="next" href="/?q=Auckland+City&amp;outcome=sold&amp;page=2#properties">Next</a>'
    first += FIX["footer"].replace(">2<", ">1<")
    assert check(first, args=ARGS[:2])["meta"]["next_page"] == 2
    odd = check(first.replace("$1,680,000", "???", 1), args=ARGS[:2])
    assert len(odd["results"]) == 23 and odd["meta"]["partial"]
    assert odd["meta"]["skipped"] == ["/auctions/epsom/example-0"]
    assert odd["meta"]["skipped_count"] == 1 and odd["meta"]["next_page"] == 2
    check(first.replace("page=2", "page=3"), 6, ARGS[:2])
    check(first.replace("outcome=sold", "outcome=unknown"), 6, ARGS[:2])
    check(first.replace('/?q=', '/other?q='), 6, ARGS[:2])
    repeated = check(first.replace("example-1", "example-0", 1), args=ARGS[:2])
    assert repeated["meta"]["skipped"] == ["card 2 repeats /auctions/epsom/example-0"]
    assert repeated["meta"]["returned"] == 23
    conflict = first.replace("example-1", "example-0", 1).replace("$1,680,000", "$680,000", 1)
    disputed = check(conflict, args=ARGS[:2])
    assert disputed["meta"]["skipped_count"] == 2 and disputed["meta"]["returned"] == 22
    assert not any(row["url"].endswith("example-0") for row in disputed["results"])
    missing = check(first.replace(' href="/auctions/epsom/example-0"', ""), args=ARGS[:2])
    assert missing["meta"]["skipped"] == ["card 1"] and missing["meta"]["returned"] == 23
    damaged = check(first.replace("Example Street", "�", 1), args=ARGS[:2])
    assert damaged["meta"]["skipped"] == ["/auctions/epsom/example-0"]
    for old, new in (("25 properties", "26 properties"), ("25 properties", "0 properties"),
                     ("Page 2", "Page 1"), ("Sold for", "Highest bid"), ("$1,680,000", "$0"),
                     ("Auckland City", "Otago"), ("Sold at auction", "Passed in"),
                     ("</html>", ""), ("22 Dec", "32 Dec"), ("pc-agency", "other")):
        check(PAGE.replace(old, new), 6)
    for old, new in (("2026", "2999"), ("Tue,", "Wed,"), ("Sold for", "Asking"),
                     ("Sold at auction", "Passed in"), ("example", "other")):
        check(FIX["detail"].replace(old, new), 6, DETAIL)
    check(FIX["detail"].replace("1,680,000", "1,650,000", 1), 6, DETAIL)
    check("", 6)
    check(PAGE, 2, ["detail", cli.SITE + "/auctions/../outside"])
    check(PAGE, 2, ["search", "--page", "0"])
    check(PAGE, 2, ["search", " "])
    check(cli.nzfetch.Blocked("challenge"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(limited, 4)["retry_after"] == "60"


def check_macrons(empty):
    # AgentProp returns a genuine zero for Ōtāhuhu but lists sales for Otahuhu.
    zero = empty.replace("Zzxqvoid", "Ōtāhuhu")
    one = (FIX["search"].replace("Auckland City", "Otahuhu")
           .replace("25 properties<small>Page 2 of 2</small>", "1 property") + FIX["card"] + "</html>")
    original = cli.BASE + "?q=%C5%8Ct%C4%81huhu"
    alternate = cli.BASE + "?q=Otahuhu"
    for spelling in ("Ōtāhuhu", "O\u0304ta\u0304huhu"):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (zero.encode(), "text/html", original), (one.encode(), "text/html", alternate)]) as fetch:
            data = cli.run(["search", spelling])
        assert len(data["results"]) == 1 and data["meta"]["source_url"] == alternate
        assert [c.args[0] for c in fetch.call_args_list] == [original, alternate]
        assert "Ōtāhuhu" in data["meta"]["note"] and "Otahuhu" in data["meta"]["note"]
    exact = one.replace("Otahuhu", "Ōtāhuhu")
    assert check(exact, args=["search", "Ōtāhuhu"])["meta"]["source_url"] == original
    for spelling, normal in (("St–Heliers", "St Heliers"), ("St Māry’s Bay", "St Marys Bay")):
        start = cli.BASE + "?" + cli.urlencode({"q": spelling})
        end = cli.BASE + "?" + cli.urlencode({"q": normal})
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (empty.replace("Zzxqvoid", spelling).encode(), "text/html", start),
                (one.replace("Otahuhu", normal).encode(), "text/html", end)]) as fetch:
            data = cli.run(["search", spelling])
        assert [c.args[0] for c in fetch.call_args_list] == [start, end]
        assert data["meta"]["source_url"] == end and data["meta"]["returned"] == 1
        assert spelling in data["meta"]["note"] and normal in data["meta"]["note"]
    check(zero.replace("Nothing matches this search", "Unavailable"), 6, ["search", "Ōtāhuhu"])
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (zero.encode(), "text/html", original), cli.nzfetch.FetchError("down")]):
        data = cli.run(["search", "Ōtāhuhu"])
    assert data["error"]["code"] == 5 and data["meta"]["source_url"] == alternate


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    check_macrons(empty)
    check(PAGE.replace("</html>", "<a rel = next href='?page=3'>Next</a></html>"), 6)
    search = ["search", "Zzxqvoid"]
    reply = (empty.encode(), "text/html", cli.BASE + "?q=Zzxqvoid")
    for flags in (["--json"], []):
        args = search + flags
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    check(empty, 6, search + ["--page", "2"])
    check("<a rel='nofollow next' href='/more'>More</a>" + empty, 6, search)
    check(PAGE.replace("</html>", "<a rel='nofollow next'>Next</a></html>"), 6)
    check(empty.replace('name="outcome" value="sold"', 'name="outcome" value="other"'), 6, search)
    check(empty.replace('name="q" value="Zzxqvoid">', 'name="q" value="lost">'), 6, search)
    check(empty, 6, search, final=cli.BASE)
    check("Site under maintenance" + empty, 6, search)
    check("<template>" + empty + "</template>", 6, search)
    check(empty, 6, search, final=cli.BASE + "?q=other")
    check(empty.split("<h2>")[0] + "<h2>0 properties</h2></html>", 6, search)
    check("<link rel='next' href='?page=2'>" + empty, 6, search)
    check("<!--" + empty + "-->", 6, search)
    check(empty.replace("Nothing matches this search", "Unavailable"), 6, search)
    check(empty.replace("</html>", FIX["card"].replace("pcard", "changed") + "</html>"), 6, search)


if __name__ == "__main__":
    check_empty()
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("sale price, dates, locations, paging and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
