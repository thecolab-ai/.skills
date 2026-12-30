#!/usr/bin/env python3
"""Offline Northland airport parking contract."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, check, fixtures
from contract_test import audit_skill


def parking_details(k, w):
    for args, url, page in ((["Bay–of–Islands Airport"], cli.KKE, k),
                            (["Bay", "of", "Islands"], cli.KKE, k),
                            (["Kerikeri Airport"], cli.KKE, k),
                            (["Whangārei Airport"], cli.WRE, w),
                            (["Whangarei District Airport"], cli.WRE, w)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", url)):
            data = cli.lookup(args)
            assert data["results"] and data["meta"]["source_url"] == url, data
            with redirect_stdout(io.StringIO()) as buf:
                assert cli.main(args) == 0
        meta = data["meta"]
        if url == cli.KKE:
            assert "Ticketless" in meta["payment"][0] and "kiosk or online" in buf.getvalue()
            assert "registration" in buf.getvalue() and meta["lost_ticket"] is None
        else:
            assert "No cash" in meta["payment"] and "Exit gate" in buf.getvalue()
            assert meta["lost_ticket"][0] == "Lost ticket fee: $40"
            assert all(t in buf.getvalue() for t in ("refund", "Processing fee: $5", "3 business days"))
            assert len(data["results"]) == 4
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", url + "/home")):
            assert cli.lookup(args)["error"]["code"] == 6
    for code, page, field in (("kke", k.replace("kiosk", "<s>kiosk</s>"), "payment"),
                              ("wre", w.replace("No cash", "<del>No cash</del>"), "payment"),
                              ("wre", w.replace("Processing fee: $5", "Processing fee: ?"), "lost_ticket"),
                              ("wre", w.replace("$80", "$80?"), "access"),
                              ("wre", w.replace("at 11 PM", "at unknown time"), "access")):
        m = check(code, page)["meta"]
        assert m["partial"] and m["missing"] and m[field] is None and m["returned"] == m["total"]
    page = w.replace("$9.00 per 24 hours", "Free")
    mixed = check("wre", page)
    assert mixed["meta"]["skipped"] == ["Band 3: After 8 days"] and len(mixed["results"]) == 3
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.WRE)):
        with redirect_stdout(io.StringIO()) as buf:
            assert cli.main(["WRE"]) == 0
        assert "Skipped 1 of 4 bands" in buf.getvalue() and "Band 3: After 8 days" in buf.getvalue()


def independent_sections(k, w):
    bold = w.replace("First hour:", "<strong>First hour:</strong>")
    assert check("wre", bold)["results"] == check("wre", w)["results"]
    start = w.index("<p><strong>Lost Ticket Policy")
    without_policy = w[:start] + w[w.index("<p><strong>Payment Options"):]
    for page in (without_policy, w.replace("<p><strong>Lost", "<p hidden><strong>Lost")):
        m = check("wre", page)["meta"]
        assert m["returned"] == 4 and m["access"] and m["payment"]
        assert m["lost_ticket"] is None and m["missing"] == ["Lost ticket policy"]
    check("wre", w.replace("</ul>", "</ul><ul><li>Extra rate</li></ul>", 1), 6)
    for code, page in (("kke", k.replace("system</p>", "system</p>Online payment suspended.")),
                       ("wre", w.replace("No cash</li>", "No cash</li>Except at the terminal."))):
        m = check(code, page)["meta"]
        assert m["payment"] is None and m["partial"] and m["returned"] == m["total"]


def paging():
    for code, page in SAMPLES.items():
        for attr in ("REL = 'next'", 'rel="nofollow next"', "rel=next"):
            check(code, page.replace("</html>", f'<a {attr} href="?page=2">More</a></html>'), 6)


def checks():
    fixtures()
    k, w = SAMPLES["kke"], SAMPLES["wre"]
    parking_details(k, w)
    independent_sections(k, w)
    paging()
    for name in ("", "Auckland", "WRE2"):
        check(name, k, 2)
    for code, sample in SAMPLES.items():
        for page in ("", "<html>blocked</html>", sample[:-7], sample + '<a rel="next">'):
            check(code, page, 6)
    for page in (k.replace("<p>$2.25</p>", ""), k.replace("90 minutes free", "30 minutes free"),
                 k.replace("inclusive", "exclusive"), k.replace("<div>", "<div hidden>", 1)):
        check("kke", page, 6)
    for page in (k.replace("$2.25", ""), k.replace("$2.25", "<s>$2.25</s>"),
                 k.replace("$1.25 /h", "$1.25 /day"), k.replace("12 hours stay", "Unknown")):
        d = check("Bay of Islands", page)
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["results"][-1] == {"band": "Daily Max - day 4 onwards", "rate": "$12 /day"}
    for page in (w.replace("First hour: Free", ""), w.replace("$9.00", "$9?"),
                 w.replace("<li>", '<li style="text-decoration:line-through">', 1)):
        d = check("WRE", page)
        assert d["meta"]["partial"] and d["meta"]["returned"] == 3 and d["meta"]["skipped"]
    d = check("Whangarei", w.replace("after-hours release", "other"))
    assert d["meta"]["partial"] and d["meta"]["access"] is None
    d = check("wre", w.replace("After 8 days", "After 1 hour"))
    assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 2
    for exc, code in ((cli.nzfetch.FetchError("timeout"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            data = cli.lookup(["WRE"])
            assert data["error"]["code"] == code and data["meta"]["source_url"] == cli.WRE
            assert data["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    checks()
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
