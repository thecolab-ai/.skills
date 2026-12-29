#!/usr/bin/env python3
"""Check depot prices and unavailable states without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/depot.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0):
    with patch.object(cli, "fetch_page", side_effect=[page]) as fetch:
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    data = run("Islington")
    m, rows = data["meta"], data["results"]
    assert m["total"] == m["returned"] == 9 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] is None and m["surcharge_url"] == cli.SURCHARGE
    assert [(r["bottle_size"], r["listed_nzd"]) for r in rows[:5]] == [
        ("2kg", "17.50"), ("4.5kg", "19.00"), ("9kg", "31.50"), ("18kg", "66.10"), ("45kg", "180.80")]
    assert "surcharges" in rows[4]["note"] and rows[4]["service"] == "refill"
    assert rows[-1]["note"] == "New bottle" and rows[-1]["listed_nzd"] == "310"
    assert all(r["service"] == "purchase" and "second hand" in r["note"] for r in rows[5:8])
    north = PAGE.replace("islington-christchurch", "rangiora").replace("Christchurch", "Rangiora")
    assert run("rangiora", page=north)["results"] == rows
    header = ('</h1><div class="ct-text-block">8AM - 5:30PM&nbsp; Sat: 9AM - 3PM</div>'
              '<div class="ct-text-block">1 Sample Road, Islington,<br>Christchurch 8000</div>'
              '<a href="tel:">Phone</a>')
    depot = PAGE.replace("</h1>", header)
    for label in ("Christchurch", "“Īslington–Christchurch”"):
        result = run(label, page=depot)
        assert result["meta"]["depot"] == "islington" and result["results"] == rows
        assert result["meta"]["address"] == "1 Sample Road, Islington, Christchurch 8000"
        assert result["meta"]["hours"] == "8AM - 5:30PM Sat: 9AM - 3PM"
    other = header.replace("8AM", "8.30AM").replace("Islington,<br>Christchurch", "<br>Rangiora")
    result = run("“Rāngiora”", page=north.replace("</h1>", other))
    assert result["meta"]["address"] == "1 Sample Road, Rangiora 8000"
    assert result["meta"]["hours"].startswith("8.30AM")
    with patch.object(cli, "fetch_page", return_value=depot), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Christchurch"]) == 0
    assert "1 Sample Road" in out.getvalue() and "Sat: 9AM - 3PM" in out.getvalue()
    mismatch = run("islington", page=depot.replace("Christchurch 8000", "Rangiora 8000"))
    assert mismatch["meta"]["hours"] is mismatch["meta"]["address"] is None
    for bad_clock in ("TBC", "19:77AM", "8:60AM", "0PM"):
        changed = run("islington", page=depot.replace("8AM", bad_clock))
        assert changed["meta"]["hours"] is None and changed["meta"]["address"].startswith("1 Sample")
        assert changed["results"] == rows
    assert m["hours"] is m["address"] is None
    run("rangiora", code=6)
    run("delivery", code=2)
    run("islington", "--page", "2", code=2)
    for tag in ("b", "strong", "span", "em"):
        styled = PAGE.replace("<div>9kg</div>", f"<div><{tag}>9kg</{tag}></div>", 1)
        assert run("islington", page=styled)["results"] == rows
    for value in ("<del>9kg</del>", "<s>9kg</s>", '<span style="display:none">9kg</span>', "??"):
        changed = run("islington", page=PAGE.replace("<div>9kg</div>", f"<div>{value}</div>", 1))
        assert changed["results"] == rows[:2] + rows[3:] and changed["meta"]["partial"]
    nested = PAGE.replace("<div>9kg</div>", "<div><div>9kg</div></div>", 1)
    kept = run("islington", page=nested)
    assert kept["results"] == rows[5:] and kept["meta"]["partial"]
    assert kept["meta"]["unreadable_sections"] == ["refill"] and kept["meta"]["total"] is None
    for bad in ("", "TBC", "$0", "<del>$31.50</del>", "$3150.1"):
        changed = run("islington", page=PAGE.replace("$31.50", bad))
        assert changed["results"] == rows[:2] + rows[3:]
        assert changed["meta"]["partial"] and changed["meta"]["skipped_count"] == 1
        assert "refill 9kg" in changed["meta"]["skipped"][0]
    for old in ("$31.50<br>", "<br>$180.80*"):
        changed = run("islington", page=PAGE.replace(old, ""))
        assert changed["results"] == rows[5:] and changed["meta"]["skipped_count"] == 5
    assert run("islington", page=PAGE.replace("$310 **", "$310"))["results"] == rows[:-1]
    assert run("islington", page=PAGE.replace("4.5kg", "2kg", 1))["results"] == rows[2:]
    assert run("islington", page=PAGE.replace("4.5kg", "2.00kg", 1))["results"] == rows[2:]
    assert run("islington", page=PAGE.replace("4.5kg", "9", 1))["results"] == rows[:1] + rows[2:]
    decimal = PAGE.replace(">18kg<", ">18.0kg<").replace(">45kg<", ">45.00kg<")
    priced = run("islington", page=decimal)["results"]
    assert priced[-1]["note"] == "New bottle" and priced[4]["note"] == rows[4]["note"]
    unmarked = decimal.replace("$310 **", "$310").replace("$180.80*", "$180.80")
    assert run("islington", page=unmarked)["results"] == priced[:4] + priced[5:-1]
    run("islington", page=PAGE.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'), code=6)
    for bad in ("", PAGE[:-12], PAGE + '<a rel="next">', PAGE.replace("GST inc.", "ex GST"),
                PAGE.replace("all invoices", "some invoices"), PAGE.replace("New 18kg", "Old 18kg"),
                PAGE.replace("Price will vary", "Fixed"), PAGE.replace("Gas bottles for sale", "Delivery")):
        run("islington", page=bad, code=6)
    run("islington", page=cli.nzfetch.FetchError("timeout"), code=5)
    run("islington", page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run("islington", page=limited, code=4)["error"]["retry_after"] == "120"


def check_empty():
    import re
    def clear(match):
        return match[1] + match[2] + "</div>"

    columns = (r'(<div class="ct-text-block" >)\s*<div>2kg</div>.*?'
               r'(</div>\s*<div class="ct-text-block" >)\$.*?</div>')
    empty = re.sub(columns, clear, PAGE, flags=re.S)
    run("islington", page=empty, code=6)
    mixed = run("islington", page=re.sub(columns, clear, PAGE, count=1, flags=re.S))
    assert len(mixed["results"]) == 4 and mixed["meta"]["unreadable_sections"] == ["refill"]
    run("islington", page=PAGE.replace("<div>2kg", "<span>2kg"), code=6)
    run("islington", page=empty.replace('></div>', '>Error</div>'), code=6)


def check_redirects():
    url, sample = cli.BASE + "lpg-gas-refill-islington-christchurch/", PAGE
    body = sample.encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", canonical)):
        assert cli.fetch_page(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", url + "/archive")):
        try:
            cli.fetch_page(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
