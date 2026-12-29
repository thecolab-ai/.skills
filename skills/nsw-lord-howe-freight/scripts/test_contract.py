#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from unittest import TestCase
from unittest.mock import patch
import cli
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_empty():
    from smoke_test import FIXTURES, invoke
    row = (FIXTURES / "voyage.html").read_text().format(
        voyage="B1", start="MON: 21-12-2026", arrival="TUE: 22-12-2026", back="WED: 23-12-2026")
    page = (f'<html><meta property="og:url" content="{cli.URL}" />'
            '<meta property="article:modified_time" content="2026-01-01T10:00:00+00:00" />'
            '<h4>The schedule may be subject to change</h4><table><thead><tr>'
            '<th>Voyage</th><th>ETD Port Macquarie</th><th>ETA Lord Howe Island</th>'
            '<th>Return from Lord Howe Island</th></tr></thead><tbody><tr></tr>' + row + '</tbody></table></html>')
    empty = page.replace(row, "")
    hidden = page.replace("<table>", "<!--<table>").replace("</table>", "</table>-->")
    withdrawn = page.replace("MON: 21-12-2026", "<s>MON: 21-12-2026</s>")
    for bad in (empty, hidden, withdrawn, page.replace("<tr ", "<row "), empty.replace("</tbody>", "Unavailable</tbody>"),
                page.replace("<th>Voyage", "<th><del>Voyage</del>"),
                page.replace("</tbody>", "</tbody><td>Omitted voyage</td>")):
        with patch.object(cli, "read_page", return_value=bad):
            assert invoke("sailings")[0] == 6


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


def check_voyages():
    from smoke_test import FIXTURES, invoke
    template = (FIXTURES / "voyage.html").read_text()
    first = template.format(voyage="B3", start="MON: 21-12-2026", arrival="TUE: 22-12-2026", back="WED: 23-12-2026")
    second = template.format(voyage="B4", start="MON: 28-12-2026", arrival="TUE: 29-12-2026", back="WED: 30-12-2026")
    header = (f'<html><meta property="og:url" content="{cli.URL}" />'
              '<meta property="article:modified_time" content="2025-01-01T10:00:00+00:00" />'
              '<h4>The schedule may be subject to change</h4><table><thead><tr>'
              '<th>Voyage</th><th>ETD Port Macquarie</th><th>ETA Lord Howe Island</th>'
              '<th>Return from Lord Howe Island</th></tr></thead><tbody>')
    page = header + first + "</tr>" + second + "</tbody></table></html>"
    with patch.object(cli, "read_page", return_value=page) as fetch:
        assert invoke("sailings", "--voyage", " “b–4” ")[1]["results"][0]["voyage"] == "B4"
        assert invoke("sailings", "--voyage", "B⁴")[0] == 2
        for bad in (second.replace("MON:", "SAT:"), second.replace("28-12", "31-12"),
                    second.replace("ETA", "ETD"), second.replace("MON:", "<s>MON:</s>"),
                    second.replace("<tr ", '<tr style="text-decoration:line-through" ')):
            fetch.return_value = page.replace(second, bad)
            code, data = invoke("sailings")
            assert code == 0 and [r["voyage"] for r in data["results"]] == ["B3"]
            m = data["meta"]
            assert m["listed"] == 2 and m["skipped_count"] == 1 and m["skipped"] == ["B4"]
            assert "B4" in m["warning"] and not m["paging_complete"]
            assert invoke("sailings", "--voyage", "B4")[0] == 6
        fetch.return_value = page.replace("B4", "?")
        assert invoke("sailings")[1]["meta"]["skipped"] == ["row 2"]


def check_site_limits():
    url = f"https://{cli.HOST}/wp-content/uploads/sample.jpg"
    page = ('<p>Cooler/Freezer/Hazardous waste by 10am</p><p>Contact Hours 6am</p>'
            '<p>Delivery Hours 6am</p><p>On Ship Departure weeks</p>'
            '<p>Cut off for Cargo General Cargo Cut off: 2pm Freezer Cargo: 8am only</p>'
            f'<p><a href="{url}">Link</a> for site map and Check Points. The speed limit is 5km/h. '
            'The maximum height clearance of vehicle and load is 3.2 metres. More text.</p>'
            '<p>Delivery of goods should occur in the week of departure between 9am and 1pm. '
            'To arrange delivery outside these hours call the office.</p>')
    row = cli.cutoffs(page)[0][0]
    assert row["site_map_url"] == url and row["site_limits"].endswith("3.2 metres.")
    assert "5km/h" in row["site_limits"]
    assert "site_limits" not in cli.cutoffs(page.replace("5km/h", "<del>5km/h</del>"))[0][0]
    struck = page.replace("<p><a", '<p style="text-decoration:line-through"><a')
    assert "site_limits" not in cli.cutoffs(struck)[0][0]
    with TestCase().assertRaises(ValueError):
        cli.cutoffs(page.replace("2pm", "<del>2pm</del>"))
    assert "site_map_url" not in cli.cutoffs(page.replace(cli.HOST, "example.invalid"))[0][0]


if __name__ == "__main__":
    check_voyages()
    check_site_limits()
    check_redirects()
    check_empty()
    assert not cli.age_warning(366)
    assert "The page revision is over 366 days old" in cli.age_warning(367)
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
