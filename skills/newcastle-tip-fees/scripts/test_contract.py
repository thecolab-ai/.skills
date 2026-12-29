#!/usr/bin/env python3
"""Exercise the schedule with selected rows in a reduced page."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixtures
from contract_test import audit_skill


def schedule():
    rows = ['<tr><td><strong>Mixed (putrescible):</strong> Sample</td><td>$123</td><td>$21</td></tr>',
            SAMPLE["tonne"], SAMPLE["split"] + SAMPLE["item"], SAMPLE["secure"]]
    page = (f'<html><link rel="canonical" href="{cli.URL}"><div class="content-page-content" data-article-content>'
            '<div class="container text-block"><p>The following fees and charges are for 2026/27 and include GST.'
            ' A minimum charge applies to most loads.</p>')
    for i, body in enumerate(rows):
        page += "<h2>" + cli.HEADINGS[i] + "</h2>"
        if i == 2:
            page += "<p>Charges per item plus weight for a mixed load</p>"
        if i == 3:
            page += "<p>Read fact sheets.</p>"
        page += "<table><thead><tr>" + "".join("<th>" + h + "</th>" for h in cli.HEADERS[i])
        page += "</tr></thead><tbody>" + body + "</tbody></table>"
        if i == 1:
            page += "<p>^Residents. Conditions apply.</p>"
        if i == 2:
            page += "<p>*Households. Domestic quantities apply.</p>"
    return page + ("<h2>Government waste levies</h2><p>Levy included for 2026/27</p>"
                   "<h2>Payment arrangements</h2><p>Additional charges possible.</p></div></div></html>")


def checks():
    fixtures()
    page = schedule()
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = datetime(2026, 7, 1)
        for args in (["--unknown"], ["--waste", " "]):
            assert cli.lookup(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = (page.encode(), "text/html", cli.URL + "/other")
        assert cli.lookup([])["error"]["code"] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL + "/")
        doc = cli.lookup(["--waste", "Gas  bottles"])
        assert doc["meta"]["partial"] and "Batteries" in doc["meta"]["missing_or_renamed"]
        assert doc["meta"]["total"] == 5 and doc["results"][0]["per_item"][1] == "Commercial - $38"
        miss = cli.lookup(["--waste", "nowhere"])["error"]
        assert miss["code"] == 6 and "incomplete" in miss["message"]
        for term in ("green–waste", "Gārden Waste"):
            assert cli.lookup(["--waste", term])["results"][0]["per_tonne"] == "$187"
        sample = page.replace(SAMPLE["split"], SAMPLE["split"].replace("Gas Bottles", "Batteries - Lead acid/Car"))
        sample = sample.replace("Sample", "Excluding fridges").replace("Mattresses (all sizes)", "Fridges/Freezers")
        sample = sample.replace("Garden organics:", "Electrical waste (e-waste) - Domestic:")
        fetch.return_value = (sample.encode(), "text/html", cli.URL)
        for term in ("“car battery”", "lead–acid batteries", "battery", "car batteries"):
            assert cli.lookup(["--waste", term])["results"][0]["per_item"][0] == "Households - FREE*"
        for term in ("ewaste", "electronic waste"):
            assert cli.lookup(["--waste", term])["results"][0]["waste_type"].startswith("Electrical")
        direct, exclusion = cli.lookup(["--waste", "fridge"])["results"]
        assert direct["per_item"] == ["$52"] and "Excluding" in exclusion["waste_type"]
        fetch.return_value = (page.encode(), "text/html", cli.URL + "/")
        # A phone instruction after the bold label is not a direct match for "phone".
        solar = SAMPLE["split"].replace("Gas Bottles</strong>", "Solar photovoltaic (PV) systems</strong><br>Phone 02 123")
        solar = solar.replace("Households - FREE*", "Panels - $17").replace("Commercial - $38", "Inverters - FREE")
        search = page.replace("Sample", "phones").replace(SAMPLE["split"], solar)
        fetch.return_value = (search.encode(), "text/html", cli.URL)
        phone, note = cli.lookup(["--waste", "phone"])["results"]
        assert "phones" in phone["waste_type"] and "Phone 02" in note["waste_type"]
        duplicate = page.replace(SAMPLE["item"], SAMPLE["item"] + SAMPLE["item"].replace("$52", "TBC"))
        fetch.return_value = (duplicate.encode(), "text/html", cli.URL)
        assert cli.lookup(["--waste", "mattress"])["error"]["code"] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL)
        with patch.object(cli, "BASELINE", [(), (), (), ()]):
            assert cli.lookup(["--waste", "nowhere"])["error"]["code"] == 2
            assert not cli.lookup([])["meta"]["partial"]
        for a, b in (("$38", ""), ("$38", "<s>$38</s>"), ('rowspan="2"', 'rowspan="3"'),
                     ("<tr><td>Commercial", "<tr hidden><td>Commercial"),
                     ("<tr><td>Commercial - $38</td></tr>", "")):
            fetch.return_value = (page.replace(a, b).encode(), "text/html", cli.URL)
            doc = cli.lookup([])
            assert doc["meta"]["skipped"] and len(doc["results"]) == 4
            assert "Gas Bottles" in doc["meta"]["skipped"][0]
            assert doc["results"][2]["per_item"] == ["$52"]
        fetch.return_value = (page.replace(SAMPLE["item"], SAMPLE["item"] * 2).encode(), "text/html", cli.URL)
        assert cli.lookup([])["meta"]["skipped_count"] == 2
        for a, b in (("Charge per tonne", "Price"), ("</html>", ""), ("2026/27", "2025/26"),
                     ("<html>", "<html hidden>"),
                     ("</html>", '<a rel="nofollow next" href="?page=2">More</a></html>'),
                     ("<p>^", "<p hidden>^"), ("<p>*", "<p>"), ("GST", "other tax"),
                     ("<table>", '<table style="display:none">'), ("</html>", '<a rel="next">Next</a></html>')):
            fetch.return_value = (page.replace(a, b).encode(), "text/html", cli.URL)
            assert cli.lookup([])["error"]["code"] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL)
        clock.now.return_value = datetime(2027, 7, 1)
        assert cli.lookup([])["error"]["code"] == 6
        for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            assert cli.lookup([])["error"]["code"] == code


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("fees_and_conditions")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
