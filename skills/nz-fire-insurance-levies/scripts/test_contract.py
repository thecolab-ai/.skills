#!/usr/bin/env python3
"""Check published levy units, caps, commencement and source failures."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/levies.html").read_text()


def run(*args, page=PAGE, day=date(2026, 7, 1), code=0, redirect=False):
    final_url = cli.URL + ("other" if redirect else "")
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final_url)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as request:
        data = cli.lookup([*args, "--json"], day)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        request.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    import re
    blank = re.sub(r'<p class="text">(?:For the purposes|The annual|The maximum).*?</p>', "", PAGE, flags=re.S)
    run(page=blank, code=6)
    run(page=blank.replace("motor", "changed"), code=6)
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"] and meta["total"] == meta["returned"] == 5
    assert meta["latest_data"] == "2026-06-06" and meta["commencement"] == "2026-07-01"
    assert meta["gst_included"] is False
    vehicle, home, contents, forest, livestock = data["results"]
    assert vehicle["annual_nzd_per_vehicle"] == "25" and vehicle["annual_cap_nzd"] is None
    assert home["annual_cents_per_100"] == contents["annual_cents_per_100"] == "10.74"
    assert home["annual_cap_nzd"] == "107.40" and home["cap_basis"] == "per dwelling"
    assert contents["annual_cap_nzd"] == "21.48" and "usually, located" in contents["cap_basis"]
    assert contents["url"].endswith("#LMS1000934")
    for row, number in ((forest, 10), (livestock, 11)):
        assert row["regulation"] == number and row["annual_cents_per_100"] == "1.94"
        assert row["annual_cap_nzd"] is row["cap_basis"] is row["annual_nzd_per_vehicle"] is None
        assert row["url"].endswith("#LMS1000937" if number == 10 else "#LMS1000938")
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL)), \
            redirect_stdout(output):
        assert cli.main(["--property", "forest"]) == 0
    assert "1.94 cents per $100 insured" in output.getvalue()
    assert "maximum" not in output.getvalue() and "None" not in output.getvalue()
    for term, row in (("“Mōtor–Vehicle”", vehicle), ("motor vehicles", vehicle),
                      ("Residential property", home), ("Contents", contents),
                      ("household–contents", contents), ("Household Property", contents), ("forests", forest)):
        assert run("--property", term)["results"] == [row]
    for old, new, kind in (("1.94 cents", "1.94 dollars", "forest"), ("a forest is", "an aircraft is", "forest"),
                           ("levy payable for livestock", "levy payable for hay", "livestock"),
                           ("livestock is 1.94", "livestock is TBC", "livestock")):
        broken = PAGE.replace(old, new, 1)
        result = run(page=broken)
        assert result["meta"]["skipped_count"] == 1 and kind in result["meta"]["skipped"][0]
        assert result["results"] == [r for r in data["results"] if r["property_type"] != kind]
        run("--property", kind, page=broken, code=6)
    for row in data["results"]:
        assert run("--property", row["property_type"])["results"] == [row]
    sentence = "1.94 cents for each $100 of the sum insured.</p>"
    for broken in (PAGE.replace("for forests", "<del>for forests</del>"),
                   PAGE.replace(sentence, sentence + '<p class="text" lang="en">Extra cap.</p>', 1),
                   PAGE.replace(sentence, sentence + "<p>Extra cap.</p>", 1)):
        run("--property", "forest", page=broken, code=6)
        assert run(page=broken)["results"] == [vehicle, home, contents, livestock]
    for changed in ("<del>$25</del>", "<span hidden>$25</span>"):
        broken = PAGE.replace("$25", changed)
        run("--property", "vehicle", page=broken, code=6)
        assert run(page=broken)["results"] == [home, contents, forest, livestock]
    commented = PAGE.replace('<p class="text">For the purposes', '<!--<p class="text">For the purposes')
    run("--property", "vehicle", page=commented.replace("$25.</p>", "$25.</p>-->"), code=6)
    run("--property", "commercial", code=2)
    run("--page", "2", code=2)
    run(day=date(2026, 6, 30), code=6)
    for before, after in [("$107.40", "$"), ("cents", "dollars"), ("$100", "$1000"), ("per dwelling", "per home")]:
        broken = PAGE.replace(before, after, 1)
        result = run(page=broken)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["Regulation 7 (residential)"]
        assert result["results"] == [vehicle, contents, forest, livestock]
        run("--property", "residential", page=broken, code=6)
    for bad in (PAGE[:-10], PAGE.replace("In force", "Repealed"), PAGE.replace("2024/255", "2024/254"),
                PAGE.replace("06 June 2026", "06 June 2027"), PAGE.replace("exclusive", "inclusive"),
                PAGE.replace("July", "unknown"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=PAGE.replace("</html>", "<link rel = 'next'></html>"), code=6)
    run(redirect=True, code=6)
    run(page="", code=4)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    run(page=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


def check_missing_rate():
    import re
    mixed = re.sub(r'<p class="text">For the purposes.*?</p>', "", PAGE, count=1, flags=re.S)
    run("--property", "vehicle", page=mixed, code=6)
    result = run(page=mixed)
    assert len(result["results"]) == 4 and result["meta"]["partial"]
    assert result["meta"]["skipped"] == ["Regulation 5 (vehicle)"]


if __name__ == "__main__":
    check_missing_rate()
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
