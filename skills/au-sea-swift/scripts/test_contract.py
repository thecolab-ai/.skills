#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_empty_results():
    import re
    from smoke_test import FIXTURES, invoke
    from unittest.mock import patch
    import cli

    sample = (FIXTURES / "schedule.html").read_text()
    for region, expected in (("nt", 0), ("qld", 6)):
        final = cli.BASE + region + "/receivals"
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", final)):
            assert invoke("nt")[0] == expected
    blank = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", sample, flags=re.S)
    tab = blank[blank.index('<div class="elementor-tab-title elementor-tab-mobile-title">Test'):]
    desktop = '<div class="elementor-tab-title elementor-tab-desktop-title">Other</div>'
    mixed = sample.replace("</html>", desktop + tab.replace("Test Islands", "Other"))
    with patch.object(cli, "fetch_text", return_value=mixed):
        assert invoke("nt", "--destination", "Test")[0] == 0
        assert invoke("nt", "--destination", "Other")[0] == 6
        code, result = invoke("nt")
        assert code == 0 and result["meta"]["partial"] and "Other" in result["meta"]["warning"]
    for page in (blank, blank.replace("</tbody>", "Unavailable</tbody>")):
        with patch.object(cli, "fetch_text", return_value=page):
            assert invoke("nt")[0] == 6


def check_voyage_search():
    from smoke_test import FIXTURES, invoke
    from unittest.mock import patch
    import cli

    page = (FIXTURES / "schedule.html").read_text()
    page = page.replace("Sample note.", "Island grouping includes Example (Alias). Via Other Bay.")
    page = page.replace("Collection information", "Freight Collection: Mon to Fri 9am excluding holidays")
    with patch.object(cli, "fetch_text", return_value=page):
        for name in ("“Sāmple–Island”", "Alias"):
            code, data = invoke("nt", "--destination", name)
            assert code == 0 and data["results"][0]["voyages"][0]["group"] == "Sample Island"
        assert invoke("nt", "--destination", "Other Bay")[0] == 2
        code, data = invoke("nt", "--destination", "Darwin Depot")
        assert code == 0 and "9am" in data["results"][0]["notes"]
        assert not data["results"][0]["voyages"] and not data["meta"]["partial"]
    row = page[page.rindex("<tr>"):page.index("</tbody>")]
    for bad in (row.replace("TBA", ""), row.replace("column-3", "column-2"), row.replace("TBA", "TB�"),
                row.replace("TBA", "<del>TBA</del>"), row.replace("<tr>", "<tr hidden>")):
        damaged = page.replace("</tbody>", bad.replace("EXAMPLE1", "BAD2") + "</tbody>")
        with patch.object(cli, "fetch_text", return_value=damaged):
            code, data = invoke("nt")
            assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert "BAD2" in data["meta"]["warning"] and data["meta"]["voyage_rows_returned"] == 1
            assert invoke("nt", "--destination", "absent")[0] == 6
    with patch.object(cli, "fetch_text", return_value=page.replace(row, "<!--" + row + "-->")):
        assert invoke("nt")[0] == 6
    # A broken second heading must never assign the next voyage to Sample Island.
    heading = page.split("<tbody>")[1].split("</tr>")[0] + "</tr>"
    for broken in (heading.replace(' class="column-1"', ''), heading.replace("<tr>", "<tr hidden>"),
                   heading.replace("Sample Island", "Samp�e Is�and"), heading.replace("Sample Island", "Other Bay")):
        changed = page.replace("</tbody>", broken.replace("Sample", "Other") +
                               row.replace("EXAMPLE1", "OTHER2") + "</tbody>")
        with patch.object(cli, "fetch_text", return_value=changed):
            assert invoke("nt")[0] == 6

    def line(*cells):
        return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"

    table = ("<table>" + line("Destination", "Collection", "Freight Receiving times")
             + line("Freezer 9am", "Chiller 10am", "Dry noon")
             + line("Freight is trans-shipped via Example")
             + line("Sample", "Tue", "Wed", "Thu", "Fri")
             + line("Other", "Announced separately") + "</table>")
    coastal = table.replace("<td>Collection</td>", "").replace("<td>Tue</td>", "")
    depot = "Friday" + table + "Tuesday" + table + "Coastal" + coastal * 2 + "Subject to change."
    qld = page.replace("Darwin Depot", cli.DEPOTS["qld"]).replace("Freight Collection: Mon to Fri 9am excluding holidays", depot)
    closed_tab = qld.replace("<div>Friday", '<div role="tabpanel" hidden="hidden">Friday')
    with patch.object(cli, "fetch_text", return_value=closed_tab):
        assert invoke("qld", "--destination", "Cairns")[0] == 0
    with patch.object(cli, "fetch_text", return_value=qld.replace("<td>Tue</td>", "", 1)):
        code, data = invoke("qld", "--destination", "Cairns")
        assert code == 0 and data["meta"]["skipped_count"] == 1 and "Sample" in data["meta"]["warning"]
        tab, = data["results"]
        assert tab["notes"] == "Subject to change." and len(tab["depot_tables"]) == 4
        last = tab["depot_tables"][-1]
        assert last["heading"] == "Coastal" and last["hours"][0] == "Freezer 9am"
        assert "via Example" in last["rows"][0]["group"] and last["rows"][0]["cells"][1] == "Wed"
    for broken in (qld.replace("Freezer 9am", "Other"), qld.replace(table, "", 1),
                   qld.replace("Freezer 9am", "<del>Freezer 9am</del>"),
                   qld.replace("Freight is trans-shipped", "Freight is trans�shipped"),
                   qld.replace("<td>Collection</td>", "<td>Delivery</td>")):
        with patch.object(cli, "fetch_text", return_value=broken):
            assert invoke("qld", "--destination", "Cairns Depot")[0] == 6


if __name__ == "__main__":
    check_voyage_search()
    check_empty_results()
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
