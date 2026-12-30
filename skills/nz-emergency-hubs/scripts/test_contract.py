#!/usr/bin/env python3
"""Exercise hub directory variants and failure states offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/kapiti.html").read_text(encoding="utf-8")
# Synthetic council venue. Retain the section markers but no council listings.
TCC = """<html>Tauranga City Council<h1>Community Emergency Hubs</h1>
Our current Community Emergency Hubs are located at:
<h4>Example Hall</h4><p>1 Example Street</p>
<a href="/Portals/0/data/community/civil_defence/files/example.pdf">Hub guide booklet: Example</a>
Community Emergency Hubs do not automatically open during an emergency.</html>"""


def run(*args, page=PAGE, code=0):
    output = io.StringIO()
    with patch.object(cli, "fetch_page", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["latest_data"] is None
    return data


def checks():
    run("kapiti", page=PAGE.replace("<main>", "<!--<main>").replace("</main>", "</main>-->"), code=6)
    run("tauranga", page=TCC.replace("<h4>", "<!--<h4>").replace("</a>", "</a>-->"), code=6)
    data = run("kapiti", "--find", "otaki")
    row, = data["results"]
    assert row["location_or_notice"] == "Ōtaki Baptist Church 2 Te Manuao Road"
    assert row["document_url"].endswith("Otaki-East-CRP-December-2025.pdf")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    closed, = run("kapiti", "--find", "North")["results"]
    assert closed["location_or_notice"] == "Closed for renovations until further notice."
    shared = PAGE.replace(closed["document_url"][len(cli.WREMO):], row["document_url"][len(cli.WREMO):])
    assert run("kapiti", "--find", "North", page=shared)["results"][0]["shared_document_link"]
    addressless = PAGE.replace("<br>2 Te Manuao Road", "")
    assert run("kapiti", page=addressless)["results"][0]["location_or_notice"] == "Ōtaki Baptist Church"
    council = run("tauranga", page=TCC)
    assert council["results"][0]["heading"] == "Example Hall"
    assert "non-commercial" in council["meta"]["licence"]
    for bad in ("", PAGE[:-16], PAGE.replace("<p>", "<b>"), PAGE.replace("Regional Hub Guide", "New"),
                PAGE.replace("Ōtaki East", "Paraparaumu North"), PAGE.replace("href=", "broken="),
                PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        run("kapiti", code=6, page=bad)
    run("tauranga", page=TCC.replace("1 Example Street", ""), code=6)
    run("tauranga", page=TCC.replace("booklet", "manual"), code=6)
    run("lower-hutt", code=6)
    run("elsewhere", code=2)
    run("kapiti", "--find", "absent", code=2)
    run("kapiti", "--find", " ", code=2)
    run("kapiti", code=4, page=cli.nzfetch.Blocked("403"))
    run("kapiti", code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run("kapiti", code=4, page=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


def area_and_partial_checks():
    data = run("Kāpiti", "--find", "Otaki–East")
    assert data["meta"]["regional_guide_url"].endswith("/Wellington-Region-Hub-Guide-July-2025.pdf")
    assert data["meta"]["total"] == 2 and data["results"][0]["heading"] == "Ōtaki East"
    for query, slug, label in (("Lower Hutt", "lower-hutt", "Lower Hutt"),
                               ("Upper–Hutt", "upper-hutt", "Upper Hutt"),
                               ("Wellington City", "wellington-hubs", "Wellington City")):
        info = run(query, page=PAGE.replace("Kāpiti Hubs", label + " Hubs"))["meta"]
        assert info["source_url"].endswith("/" + slug) and info["area"] == label
    broken = PAGE.replace("href=", "broken=", 1)
    remaining = run("kapiti", page=broken)
    assert remaining["results"][0]["location_or_notice"].startswith("Closed")
    info = remaining["meta"]
    assert info["partial"] and info["returned"] == 1 and info["total"] == 2
    assert info["skipped_count"] == 1 and info["skipped"] == ["Ōtaki East"] and "Ōtaki East" in info["note"]
    with patch.object(cli, "fetch_page", return_value=broken), redirect_stdout(io.StringIO()) as output:
        assert cli.main(["Kāpiti"]) == 0
    assert "Ōtaki East" in output.getvalue() and info["regional_guide_url"] in output.getvalue()
    run("kapiti", "--find", "Otaki", page=broken, code=6)
    paths = [row["document_url"][len(cli.WREMO):] for row in run("kapiti")["results"]]
    footer = PAGE.replace("</main>", f'</main><footer><a href="{paths[0]}">Download plan</a></footer>')
    guide = PAGE.replace(info["regional_guide_url"][len(cli.WREMO):], paths[0])
    for duplicate in (footer, guide):
        assert not run("kapiti", page=duplicate)["results"][0]["shared_document_link"]
    shared = PAGE.replace(paths[0], paths[1]).replace("<p>", "<b>", 1)
    assert run("kapiti", page=shared)["results"][0]["shared_document_link"]
    council = TCC.replace("<h4>", "<h4>Odd Hall</h4><p></p><h4>")
    data = run("TAURANGA", "--find", "Example", page=council)
    assert data["meta"]["skipped"] == ["Odd Hall"] and data["meta"]["total"] == 2
    assert "regional_guide_url" not in data["meta"]
    assert data["results"][0]["heading"] == "Example Hall"
    run("tauranga", "--find", "Odd", page=council, code=6)


if __name__ == "__main__":
    area_and_partial_checks()
    page = "".join(line for line in PAGE.splitlines(True) if "column--icon-image" not in line or "Regional Hub Guide" in line)
    run("kapiti", page=page, code=6)
    board = TCC.split("<h4>")[0] + TCC.split("</a>")[1]
    run("tauranga", page=board, code=6)
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = PAGE.encode(), "text/html", cli.INDEX + "/kapiti/"
        assert cli.lookup(["kapiti"])["results"]
        get.return_value = PAGE.encode(), "text/html", cli.INDEX
        assert cli.lookup(["kapiti"])["error"]["code"] == 6
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
