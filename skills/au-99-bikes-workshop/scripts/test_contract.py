#!/usr/bin/env python3
"""Exercise both fee tables, incomplete schedules and upstream errors."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, counts, fixture
from contract_test import run_contract_test


def run(query, code, sources, final=cli.URL):
    replies = [(page.encode(), "text/html", final) if isinstance(page, str) else page for page in sources]
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), counts(), redirect_stdout(out):
        assert cli.main([query, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    assert "latest_data" not in data["meta"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_packages():
    priced = PAGE
    for package in cli.PACKAGES:
        amount = "Full Price $109 Club Price $89"
        if package == "Premium":
            amount = "Full Price from $319 Club Price <span>from $259</span>"
        title = f'<span class="package-name">{package}</span>'
        priced = priced.replace(title, f"{title}<div>{amount}</div>")
    data = run("premium", 0, [priced])
    assert data["meta"]["total"] == 6 and not data["meta"]["partial"]
    assert data["results"] == [dict(table="Service Packages", service="Premium",
                                    full_price="from $319", club_price="from $259")]
    assert run("tune up", 0, [priced])["results"][0]["club_price"] == "$89"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(priced.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Premium"]) == 0
    assert "Premium | Full from $319 | Club from $259" in out.getvalue()
    broken = priced.replace("from $319", "POA")
    assert run("tune–up", 0, [broken])["meta"]["skipped"] == ["Service Packages row 5 (Premium)"]
    run("Premium", 6, [broken])
    run("Premium", 6, [priced.replace("Basic", "Kids")])


def check_partial():
    for bad in (PAGE.replace("$35 EA", "$35 per hour"), PAGE.replace("$50 EA", ""),
                PAGE.replace('colspan="5"', 'colspan="6"'), PAGE.replace("Not Included", "unknown"),
                PAGE.replace("<td>$60 EA</td>", ""), PAGE.replace("addon-price-cell", "rate"),
                PAGE.replace("Tyre / Tube", "Tyre \ufffd Tube")):
        data = run("hub", 0, [bad])
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 3
        assert len(m["skipped"]) == 1 and " row " in m["skipped"][0]
        assert "Hub Overhaul" in m["skipped"][0] or "Tyre" in m["skipped"][0]
        assert data["results"] and all("Hub Overhaul" in r["service"] for r in data["results"])
        run("missing", 6, [bad])
    bad = PAGE.replace("$105", "")
    assert run("scooter", 6, [bad])["meta"]["skipped"] == ["All Service Options row 2 (Tyre / Tube Change)"]
    assert run("hub", 0, [PAGE.replace("$35 EA", "")])["results"][0]["table"] == "Service Add–ons"
    assert run("hub", 0, [PAGE.replace("addon-price-cell", "rate")])["results"][0]["with_service"] == "$35 EA"
    run("hub", 6, [PAGE.replace("$35 EA", "").replace("$30", "")])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)), \
            counts(), redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main(["hub"]) == 0
    assert "Skipped 1" in err.getvalue() and "Tyre / Tube" in err.getvalue()
    assert "2 of 3" in out.getvalue()


def check_substrings():
    exclusion = "Tyre / Tube Install^ (Excl. Internal Gear Hub / Electric Bikes)"
    page = PAGE.replace("Tyre / Tube Change", exclusion)
    for query in ("Hub / Electric", "Electric Bik", "eBike"):
        row, = run(query, 0, [page])["results"]
        assert row["service"] == exclusion


def check_table_alignment():
    for bad in (PAGE.replace("<th>Service", '<th colspan="2">Service'),
                PAGE.replace("<th>Service", "<td></td><th>Service"),
                PAGE.replace("<td>Full Price", '<td colspan="2">Full Price'),
                PAGE.replace("<td>$60 EA", '<td rowspan="2">$60 EA')):
        run("hub", 6, [bad])


def checks():
    fixture()
    check_substrings()
    check_table_alignment()
    check_partial()
    check_packages()
    data = run("HUB", 0, [PAGE])
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 3 and data["meta"]["returned"] == 2
    assert data["meta"]["currency"] == "AUD" and data["meta"]["includes_gst"]
    row, = run("scooter", 0, [PAGE.replace("$105", "From $105")])["results"]
    assert row["full_price"] == "From $105" and row["club_price"] == "$79"
    for term in ("tyre/tube", "e–scooter tyre", "escooter tube", "scooter tyre/tube"):
        row, = run(term, 0, [PAGE])["results"]
        assert row["group"] == "E-Scooters^" and row["full_price"] == "$105"
    ebike = PAGE.replace("Tyre / Tube Change", "Electric Bike Tyre/Tube")
    assert run("ebike", 0, [ebike])["results"][0]["service"] == "Electric Bike Tyre/Tube"
    run("missing", 2, [PAGE])
    run("hub", 6, [PAGE], final=cli.URL + "/archive")
    run("hub", 0, [PAGE], final=cli.URL + "/")
    run("", 2, [])
    run("--page", 2, [])
    for bad in ("", PAGE[:-10], PAGE.replace("AUD", "USD"), PAGE.replace("With Service", "Member"),
                PAGE.replace("<html>", '<html><link rel="next">'), PAGE.replace("Premium", "Standard"),
                PAGE.replace("E-scooter repairs", "All repairs"), PAGE.replace("service-options", "changed"),
                PAGE.replace("Wheels", ""), PAGE.replace("E-Scooters^", "Wheels")):
        run("hub", 6, [bad])
    run("hub", 5, [cli.nzfetch.FetchError("timeout")])
    run("hub", 4, [cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run("hub", 4, [limited])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
