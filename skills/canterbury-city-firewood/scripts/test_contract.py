#!/usr/bin/env python3
"""Verify load price labels, sitemap identity, stale and damaged input offline."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from unittest.mock import patch
import cli
from smoke_test import INDEX, NOW, PAGE, PAGES, ROOT, check
from contract_test import audit_skill


def query(*args, index=INDEX, pages=PAGES, page=PAGE, code=0):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli, "fetch_text", side_effect=[index, pages, page]):
        clock.now.return_value = NOW
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["results"] == []
    return data


def cases():
    check()
    m = query("wood", "--search", "kiln dried")["meta"]
    assert m["returned"] == 2 and m["total"] == 6 and m["latest_data"].startswith("2026-10-01")
    assert query("delivery", "--search", "KAIAPOI")["results"][0]["charge_per_load"] == "$30"
    offcuts = query("wood", "--search", "“Offcuts”")
    assert [r["name"] for r in offcuts["results"]] == ["Kiln Dried Off Cuts"]
    assert offcuts["meta"]["local_delivery"] == query("delivery", "--search", "Kaiapoi")["results"][0]
    assert query("wood", "--search", "ready–to–burn")["meta"]["returned"] == 2
    assert query("--search", "Būrn later")["results"][0]["name"] == "Dry It Yourself Oregon"
    query("delivery", "--search", "burn later", code=2)
    broken = PAGE.replace("$255", "TBC")
    miss = query("wood", "--search", "pine", page=broken, code=6)
    partial = miss["meta"]
    assert partial["skipped_count"] == 1 and "Kiln Dried Pine" in partial["skipped"][0]
    conflict = query("wood", page=PAGE.replace("$30</td>", "$32</td>"))["meta"]
    assert conflict["local_delivery"] is None and "Kaiapoi" in conflict["skipped"][0]
    second_fee = '<tr><td>Most Christchurch suburbs, and Kaiapoi</td><td>$32</td></tr>'
    contradictory = PAGE.replace("<tr> <td>Further out", second_fee + "<tr> <td>Further out")
    conflicting = query("wood", page=contradictory)["meta"]
    assert conflicting["local_delivery"] is None and conflicting["skipped_count"] == 2
    query("delivery", "--search", "Kāiapoi", page=contradictory, code=6)
    out = io.StringIO()
    hit = query("wood", "--search", "offcuts", page=broken)
    with patch.object(cli, "lookup", return_value=hit), redirect_stdout(out):
        assert cli.main(["wood", "--search", "offcuts"]) == 0
    assert "Kaiapoi $30 delivery per load" in out.getvalue() and "Skipped 1" in out.getvalue()
    out = io.StringIO()
    with patch.object(cli, "lookup", return_value=miss), redirect_stderr(out):
        assert cli.main(["wood", "--search", "pine"]) == 6
    assert "Skipped 1" in out.getvalue() and "Kiln Dried Pine" in out.getvalue()
    for args in (("bad",), ("--search", " "), ("wood", "--search", "Lyttelton"), ("--page", "2")):
        query(*args, code=2)
    for xml in ("", INDEX.replace("cityfirewood", "other"), INDEX.replace("_1.", "_2.")):
        query(index=xml, code=6)
    assert "Stale" in query(pages=PAGES.replace("2026", "2024"))["meta"]["note"]
    for old in ("2099", ""):
        query(pages=PAGES.replace("2026", old), code=6)
    query(pages=PAGES.replace("price-list", "other"), code=6)
    query(page=PAGE.replace("</html>", '<link rel="canonical" href="/pages/archive"></html>'), code=6)
    for old, new in (("</html>", ""), ("</html>", "<a rel='next'></a></html>"),
                     ("</html>", '<a href="/page/2" rel="nofollow next">Next</a></html>'),
                     ("Burn later", "Green"), ("Current Delivery", "Old Delivery")):
        query(page=PAGE.replace(old, new), code=6)
    for old, new in (("6m³ load", "5m³ load"), ("$255", "$2,55"), ("$170", "<s>$170</s>"),
                     ("$170", ""), ("$50 to $55", "$75 to $50"), ("$510", "<span hidden>$510</span>"),
                     ("$30<br>", "$50<br>"), ("$30</td>", "$32</td>")):
        d = query(page=PAGE.replace(old, new, 1))
        assert d["meta"]["partial"] and d["meta"]["returned"] == 5, old
    dup = query(page=PAGE.replace("Kiln Dried Off Cuts", "Kiln Dried Pine"))
    assert dup["meta"]["skipped_count"] == 2
    table = PAGE.replace("<th>3m³", "<th>2m³", 1)
    assert query(page=table)["meta"]["returned"] == 4
    query("wood", "--search", "pine", page=table, code=6)
    query(pages=cli.nzfetch.Blocked("403"), code=4)
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    d = query(index=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert d["error"]["retry_after"] == "45"


def check_redirects():
    url = cli.INDEX.replace("sitemap.xml", "sitemap_pages_1.xml?from=1&to=2")
    body = PAGES.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url.split("?")[0] + "?to=2&from=1")):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url.split("?")[0])):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    cases()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
