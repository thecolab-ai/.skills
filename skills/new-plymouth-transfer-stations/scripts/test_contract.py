#!/usr/bin/env python3
"""Exercise station scoping and fee tables offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/stations.html").read_text()


def run(*args, page=PAGE, failure=None, final=None, day="2026-07-01", expected=0):
    def fetch_page(url, **kwargs):
        if failure:
            raise failure
        return page.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch_page), \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day)):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    run(final=cli.URL.rstrip("/"))
    run(final=cli.URL + "old", expected=6)
    run(page=PAGE.replace("</html>", '<a href="?page=2">More</a></html>'), expected=6)
    for target in ("/archive/page/2/", "page/2/"):
        run(page=PAGE.replace("</html>", f'<a href="{target}">Next</a></html>'), expected=6)
    run(page=PAGE.replace("b_panel", "c_panel").replace("b_button", "c_button"), expected=6)
    run(page=PAGE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'), expected=6)
    run(page="<template>" + PAGE.replace("</html>", "</template></html>"), expected=6)
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 3
    assert "observed dates" in meta["public_holidays"] and meta["latest_data"] == "2026/27"
    bullets = "- Example exclusion\n- Second exclusion"
    assert bullets in meta["green_waste_notes"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL)), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 8, 1)):
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--station", "Tongaporutu"]) == 0
        assert bullets in out.getvalue()
    bag, trailer, recycling = meta["council_schedule"]["fees"]
    assert bag["green_waste"] == "$4 per bag" and bag["landfill"] == "$9 per bag"
    assert trailer["green_waste"] == "$10.00 per m³" and trailer["landfill"] == "Not accepted"
    assert recycling["green_waste"] is None and recycling["landfill"] == "No charge"
    private = run("--station", "New Plymouth")
    assert private["results"][0]["operator"] == "Enviro NZ"
    assert "council_schedule" not in private["meta"]
    okato, = run("--station", "ōKATO", day="2027-06-30")["results"]
    assert okato["address"] == "2 Example Road, Okato" and "1pm to 3pm" in okato["hours"]
    assert "No EFTPOS." in run("--station", "Tongaporutu")["results"][0]["notes"]
    assert run("--station", "“Ōkato Transfer–Station”")["results"] == [okato]
    assert run("--station", "2 Example Rd.")["results"] == [okato]
    assert run("--station", "Example St")["results"] == private["results"]
    assert len(run("--station", "Example Rd")["results"]) == 2
    waiver = meta["council_schedule"]["waiver"]
    assert waiver["notice"] == "Ask prior to drop-off."
    assert waiver["criteria"] == ["Volunteer event", "Charity with exceptions", "Unfunded disaster"]
    assert "waiver" not in private["meta"]
    for bad, name in (("Open Sunday", "Okato"), ("does not accept green waste", "Tongaporutu"),
                      ("prices differ", "New Plymouth")):
        broken = PAGE.replace(bad, "", 1)
        partial = run(page=broken)
        info = partial["meta"]
        assert info["skipped_count"] == 1 and info["skipped"] == [name]
        assert info["total"] == 3 and info["returned"] == len(partial["results"]) == 2
        run("--station", name, page=broken, expected=6)
    for bad, name in (("$4 per bag", "Example bag"), ("<td>No charge</td>", "Example recycling")):
        partial = run(page=PAGE.replace(bad, ""))
        schedule = partial["meta"]["council_schedule"]
        assert len(schedule["fees"]) == 2 and schedule["skipped_count"] == 1 and name in schedule["skipped"][0]
    broken = PAGE.replace("Open Sunday", "", 1).replace("$4 per bag", "")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.URL)), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 8, 1)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
        assert all(t in out.getvalue() for t in ("Skipped stations | 1 | Okato", "Example bag", "Unfunded disaster"))
    duplicate = run(page=PAGE.replace("Example recycling", "Example bag"))["meta"]["council_schedule"]
    assert duplicate["skipped_count"] == 2 and duplicate["fees"] == [trailer]
    conflict = PAGE.replace("Example recycling", "Example bag").replace("$4 per bag", "?")
    mixed = run(page=conflict)["meta"]["council_schedule"]
    assert mixed["skipped_count"] == 2 and mixed["fees"] == [trailer]
    misplaced = run(page=PAGE.replace("Example recycling", "$99"))
    assert misplaced["meta"]["council_schedule"]["skipped"] == ["Fee row 3"]
    run("--station", " ’ ", failure=cli.nzfetch.FetchError("unnecessary request"), expected=2)
    assert run("--station", "Ōkato", page=PAGE.replace("E-Waste", "E–Waste"))["results"][0]["station"] == "Okato"
    run("--station", "nowhere", expected=2)
    run("--page", "2", expected=2)
    for day in ("2026-06-30", "2027-07-01"):
        run(day=day, expected=6)
    for old, new in (("2026/27", "2026/28"), ("Okato and Tongaporutu", "Okato"),
                     ("<li>Unfunded disaster</li>", ""), ("Landfill", "Green waste"),
                     ("b_panel", "c_panel"), ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert old in PAGE
        run(page=PAGE.replace(old, new, 1), expected=6)
    for bad in ("", "Please sign in", PAGE + PAGE):
        run(page=bad, expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
