#!/usr/bin/env python3
"""Check coverage, duplicates, partial records and error behaviour offline."""
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    start = PAGE.index('<div class="views-row">')
    end = PAGE.index('<div class="views-row">', start + 1)
    row = PAGE[start:end]
    for inert in (f"<template>{row}</template>", f"<!--{row}-->", f"<script>{row}</script>",
                  f"<section hidden>{row}</section>"):
        assert fixture(page=PAGE[:start] + inert + PAGE[end:])["error"]["code"] == 6
    for extra in ("<title>502 Bad Gateway</title>", '<link REL = "next" href="?page=2">'):
        assert fixture(page=extra + PAGE)["error"]["code"] == 6
    matches = fixture("--location-contains", "NT")["results"]
    assert [r["location"] for r in matches] == ["Logan Central, QLD"]
    assert fixture("--location-contains", " ")["error"]["code"] == 2
    assert fixture("--location-contains", "QLD", "--location", "NT")["error"]["code"] == 2
    assert fixture("--location", "NT")["error"]["code"] == 2  # Logan Central
    nt = PAGE.replace("Vaucluse, NSW", "Larrakeyah, NT")
    for term in ("nt", "“Nōrthern–Territory”", "Larrakeyah"):
        assert [r["entry"] for r in fixture("--location", term, page=nt)["results"]] == [2]
    vic = PAGE.replace("Vaucluse, NSW", "Victoria").replace("Punchbowl, NSW", "Point Cook, VIC")
    assert len(fixture("--location", "vic", page=vic)["results"]) == 2
    assert len(fixture("--location", "Victoria", page=vic)["results"]) == 2
    charge = PAGE.replace("Suspension under section 201A", "Without Conviction")
    assert fixture("--sanction", "without–conviction", "--location", "QLD", page=charge)["results"][0]["entry"] == 1
    assert fixture("--sanction", "Conviction", page=charge)["error"]["code"] == 2
    label = "<dt>Type of sanction:</dt>\n<dd>Suspension under section 201A</dd>"
    assert label in PAGE
    for hidden in (f"<!--{label}-->", f"<template>{label}</template>", f"<script>{label}</script>"):
        page = PAGE.replace(label, hidden)
        assert fixture("--location", "Logan", page=page)["results"][0]["sanction"] is None
        assert fixture("--sanction", "Suspension under section 201A", "--location", "Logan",
                       page=page)["error"]["code"] == 2
    assert fixture("--sanction", " ’ ")["error"]["code"] == 2
    for args in (["--location", "NZ"], ["--name", " "], ["--name", "Bondi", "--location", "QLD"], ["--other"]):
        assert fixture(*args)["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("of <strong>3", "of <strong>4"),
                 PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("Last updated", "Other"), PAGE.replace("Provider:", "Agent:")):
        assert fixture(page=page)["error"]["code"] == 6
    assert "over 180" in fixture(now=datetime(2027, 7, 1))["meta"]["notice"]
    for now in (datetime(2026, 12, 21),):
        assert fixture(now=now)["error"]["code"] == 6
    for old, new in (("9 November 2026", ""), ("9 November 2026", "10 November 2026"),
                     ("Service type:", "Other:"), ("Provider:", "Location:"), ("</dd>", "")):
        page = PAGE.replace(old, new, 1)
        data = fixture(page=page)
        assert data["meta"]["partial"] and len(data["results"]) == 2
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["entry"] == 1
        assert data["meta"]["skipped"][0]["heading"] == "Mother's Choice Family Day Care"
        assert fixture("--location", "Logan", page=page)["error"]["code"] == 6
    page = PAGE.replace("Bankstown Childcare Academy Pty Ltd", "The Little Kids School Preschool")
    matches = fixture("--name", "Little Kids", page=page)["results"]
    assert len(matches) == 2 and matches[0]["end_date"] != matches[1]["end_date"]
    # A charge entry can explicitly state Without Conviction.
    block = """<h2>Example</h2><dt>Provider:</dt><dd>Example</dd><dt>Location:</dt><dd>Victoria</dd>
    <dt>Type of sanction:</dt><dd>Without Conviction</dd><dt>Charge:</dt><dd>Example charge</dd>
    <dt>Date of effect:</dt><dd><time datetime="2026-03-24T12:00:00Z">24 March 2026</time></dd>"""
    row = cli.entry(block, 1)
    assert row["sanction"] == "Without Conviction" and row["service_type"] is None
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            data = cli.lookup(["--json"])
        assert data["error"]["code"] == code and data["results"] == []
        if exc.retry_after:
            assert data["error"]["retry_after"] == "20"


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout, redirect_stderr

    filtered = (ROOT / "tests/fixtures/empty.html").read_text()
    assert fixture(page=filtered)["error"]["code"] == 6
    # Preserve the verified empty view with the unfiltered register's dropdowns.
    empty = filtered.replace('value="review" selected="selected">Under Review',
                             'value="All" selected="selected">- Any -').replace(
                                 'value="nt" selected="selected">NT', 'value="All" selected="selected">- Any -')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL + "?page=2")):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL + "/")):
        assert cli.lookup([])["error"]["code"] == 6
    assert fixture(page="<title>Service unavailable</title>" + empty)["error"]["code"] == 6
    header = PAGE.split('<div class="views-row">')[0]
    counted = header.replace("1 - 3", "0 - 0").replace("of <strong>3", "of <strong>0") + "</div></main></html>"
    assert fixture(page=counted)["meta"]["total"] == 0
    marker = '<div id="block-gurney-views-block-childcare-enforcement-register"'
    hidden = counted.replace(marker, "<!--" + marker).replace("</main>", "</main>-->Service unavailable")
    assert fixture(page=hidden)["error"]["code"] == 6
    for extra in ("Maintenance", "<dl></dl>", "<!-- hidden -->"):
        assert fixture(page=counted.replace("</main>", extra + "</main>"))["error"]["code"] == 6
    for extra in ("Now showing 1 - 75 of 75 services.", "Unable to load results", '<div class="view-content"></div>'):
        assert fixture(page=empty.replace('<div class="view-filters">', extra + '<div class="view-filters">'))["error"]["code"] == 6
    for extra in ("Maintenance", '<div class="view-content">Changed</div>'):
        assert fixture(page=empty.replace("</form>", "</form>" + extra))["error"]["code"] == 6
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "fetch", return_value=empty), redirect_stdout(out), redirect_stderr(out):
            assert cli.main(flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No enforcement entries listed" in out.getvalue()
    for damaged in (empty.replace("edit-submit-childcare-enforcement-register", "changed"),
                    empty.replace("</form>", ""), empty.replace("view-filters", "other")):
        assert fixture(page=damaged)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    tests()
    print("[PASS] register counts, filters, incomplete entries and transport errors")
    raise SystemExit(run_contract_test(ROOT))
