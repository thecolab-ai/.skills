#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture


def run(args, code, page=PAGE, final=cli.BASE):
    output = StringIO()
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cards():
    url = "https://www.postie.co.nz/store-detail/northern/demo"
    page = PAGE.replace('<a><p', f'<a href="{url}"><p', 1)
    page = page.replace("1 Test Rd", "1 Māia–Street, King’s Mall")
    page = page.replace('<span class="storeHr', '<span>Phone</span><a href="tel:000"> 000 </a><span class="storeHr', 1)
    page = page.replace("We are closed.", "We are closed. Visit King’s Mall.")
    rows = run(["Maia-Street"], 0, page)["results"]
    assert len(rows) == 1 and rows[0]["phone"] == "000" and rows[0]["store_url"] == url
    assert run(["King's Mall"], 0, page)["results"] == rows
    assert run(["Other"], 0, page)["results"][0]["phone"] is None
    assert run(["Demo"], 0, page.replace(url, "https://example.org/"))["results"][0]["store_url"] is None
    broken = page.replace('"sunday":null', '"sunday":[]')
    stdout, stderr = StringIO(), StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.BASE)), \
            redirect_stdout(stdout), redirect_stderr(stderr):
        assert cli.main([]) == 0
    assert "Listed phone 000" in stdout.getvalue() and url in stdout.getvalue()
    assert "1 of 2 listings" in stdout.getvalue() and "Skipped 1" in stderr.getvalue() and "Other" in stderr.getvalue()


def partial():
    for old, new in (('"sunday":null', '"sunday":[]'), ('>Other<', '>Missing<'),
                     ('"holidayhours":""', '"holidayhours":1,"holidayhours":""'),
                     ('data-id="2"', 'data-id="3"'), ('</a>We are closed.', '</a>Different')):
        page = PAGE.replace(old, new)
        out = run([], 0, page)
        assert [r["branch"] for r in out["results"]] == ["Demo"]
        meta = out["meta"]
        assert meta["total"] == 2 and meta["skipped_count"] == 1 and meta["returned"] == 1
        assert meta["skipped"] == ["Missing" if old == ">Other<" else "Other"]
        assert run(["Other"], 6, page)["meta"]["skipped"] == meta["skipped"]
        run(["unknown"], 6, page)
    assert run([], 0, PAGE.replace("5pm", "\ufffd"))["meta"]["skipped"] == ["Demo"]
    assert run([], 0, PAGE.replace(">Other<", "><"))["meta"]["skipped"] == ["card 2"]
    assert run([], 0, PAGE.replace("j-storehour", "gone", 1))["meta"]["skipped"] == ["Demo"]


def odd_cards():
    for notice in ("Our last trading day was Sunday.", "Final day of trading was Monday."):
        page = PAGE.replace("We are closed.", notice + " Visit Demo Mall.")
        run(["Demo Mall"], 2, page)
        assert run(["Other"], 0, page)["results"][0]["address_or_notice"].startswith(notice)
    # A malformed object cannot stand for unpublished hours.
    page = PAGE.replace('"sunday":null', '"sunday":{"hour":1,"hour":2}')
    assert run([], 0, page)["meta"]["skipped"] == ["Other"]
    run(["Other"], 6, page)


def check_cli():
    check_fixture()
    check_cards()
    partial()
    odd_cards()
    empty = PAGE.split("window.ga_stores = ")[0] + "window.ga_stores = {};</script></html>"
    run([], 6, empty)
    run([], 6, PAGE.replace("</html>", "<link rel = next></html>"))
    run([], 6, PAGE.replace("</html>", '<a href="?page=2" rel="nofollow next">Next</a></html>'))
    run([], 0, PAGE + '<a href="detail" rel="external next-item">Detail</a>')
    run([], 6, final=cli.BASE + "/maintenance")
    run([], 0, final=cli.BASE + "/")
    run([], 6, PAGE.split('<div class="storeItem">')[0] + "</html>")
    run([], 6, PAGE.replace('class="storeItem"', 'class="other"'))
    run([], 6, empty.replace("</html>", "Unavailable</html>"))
    run([], 6, empty.replace("</html>", "<a rel='next'>Next</a></html>"))
    search = ["Tēplace"]
    data = run(search, 0)
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert run(["test town"], 0)["meta"]["returned"] == 2
    assert run(["Other"], 0)["results"][0]["address_or_notice"] == "We are closed."
    run(["unknown"], 2)
    run([" "], 2)
    run(["--page", "2"], 2)
    for old, new in (("holidayhours", "changed"), ("sunday", "day"), ('data-id="2"', 'data-id="1"'),
                     ("</html>", ""), ('"visible":1', '"visible":0'),
                     ('"2":{', '"1":{'), ("<html>", '<a rel="next">')):
        run(search, 6, PAGE.replace(old, new))
    run(search, 6, "")
    run(search, 4, "Client Challenge")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["listed hours", "closure notices", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
