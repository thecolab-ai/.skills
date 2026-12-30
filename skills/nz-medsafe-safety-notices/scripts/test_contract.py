#!/usr/bin/env python3
"""Test incomplete notices and unexpected Medsafe responses."""
import json
from contextlib import redirect_stdout
from io import StringIO
import subprocess
import sys
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


def check_search():
    page = PAGE.replace("model X", "Sensor US G7 (lots 12345 and 12346)")
    assert sample("--find", "Sensor G7", page=page)["results"] == sample(page=page)["results"][:1]
    for query in ("Sensor G7", "“Sēnsor” — 12346", "G7 device", "12345 Sensor"):
        result = sample("--find", query, "--kind", "‘Alert’", page=page)
        assert result["results"] == sample(page=page)["results"][:1]
    for query in ("Sensor 1234", "G7 Sample", "Sensor absent"):
        assert sample("--find", query, page=page)["error"]["code"] == 2
    assert sample("--find", "Sensor G7", "--kind", "monitoring", page=page)["error"]["code"] == 2
    for args in (("--find", "absent", "--find", "Sample"), ("--kind", "alert", "--kind", "monitoring")):
        assert sample(*args)["error"]["code"] == 2
    broken = page.replace("3 December 2024</td>", "bad date</td>")
    assert sample("--find", "Sensor G7", page=broken)["error"]["code"] == 6
    assert sample(page="<h1>Service unavailable</h1>" + PAGE)["error"]["code"] == 6


def check_logo():
    page = PAGE.replace("Update -", "Monitoring closed -")
    data = sample(page=page)
    assert [r["m2_logo"] for r in data["results"]] == [False, True, False]
    assert data["results"][1]["topic"] == "Monitoring closed - Sample notice"
    output = StringIO()
    with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(output):
        assert cli.main([]) == 0
    assert output.getvalue().count("M² logo") == 1
    spaced = page.replace('alt="M² logo"', 'alt = "M&sup2; logo"')
    assert sample(page=spaced)["results"] == data["results"]


def check_index_boundary():
    commented = PAGE.replace('<h3 id="recent">', '<!--<h3 id="recent">').replace("</table>", "</table>-->")
    assert sample(page=commented).get("error", {}).get("code") == 6
    for markup in ("<a href='/page/2/'>Next</a>", '<a href="?pageNumber=2">More</a>',
                   "<button>Load more</button>"):
        page = PAGE.replace("</table>", "</table>" + markup)
        assert sample(page=page).get("error", {}).get("code") == 6, markup


def check_availability():
    for banner in ("<h1>Maintenance</h1>", "<h1>Scheduled maintenance</h1>"):
        assert sample(page=banner + PAGE).get("error", {}).get("code") == 6
    for message in ("Service temporarily unavailable", "Service unavailable"):
        page = PAGE.replace("</table>", f"<p>{message}</p></table>")
        assert sample(page=page).get("error", {}).get("code") == 6
    for extra in ("<!-- Service unavailable -->", "<a>Device maintenance guidance</a>"):
        assert sample(page=extra + PAGE)["results"] == sample()["results"]
    title = PAGE.replace("model X", "model X unavailable during maintenance")
    assert sample(page=title)["meta"]["returned"] == 3


def check_inert_topic():
    inert = PAGE.replace("model X", "<template>model X</template>")
    assert sample(page=inert)["meta"]["skipped_count"] == 1
    assert sample("--find", "model X", page=inert)["error"]["code"] == 6


def tests():
    fixtures()
    for args in (["--find", ""], ["--find", "Unknown"], ["--find", "Sample", "--kind", "alert"],
                 ["--kind", "device"]):
        assert sample(*args)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--all", "--json"], capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    wrapped = PAGE.replace("</thead>", '</thead><!-- index --><tbody class="items">').replace("</table>", "</tbody></table>")
    assert sample(page=wrapped)["results"] == sample()["results"]
    for bad in (wrapped.replace('<tbody class="items">', '<tbody hidden>'),
                wrapped.replace("</tbody>", "")):
        assert sample(page=bad).get("error", {}).get("code") == 6
    orphan = PAGE.replace("</thead>\n<tr>", "</thead>").replace("</tr>\n<tr>", "<tr>", 1)
    assert sample(page=orphan).get("error", {}).get("code") == 6
    for bad in ("", "denied", PAGE[:-10], PAGE.replace("Product Type", "Different"),
                PAGE.replace("Revised: 3 December 2024", "Revised: 1 January 2999"),
                PAGE.replace("<td>", "<th>"), PAGE.replace("AlertsArchive.asp", "more"),
                '<a rel="next">' + PAGE):
        assert sample(page=bad)["error"]["code"] == 6
    for link in ("<a rel='next' href='SafetyCommunications.asp?start=25'>Next</a>",
                 '<link href="?offset=30" rel=next>', '<a rel="nofollow next">Next</a>'):
        paged = PAGE.replace('<h3 id="archive">', link + '<h3 id="archive">')
        assert sample(page=paged).get("error", {}).get("code") == 6
    for attr in ("hidden", 'style="display:none"', 'style="visibility:hidden"'):
        page = PAGE.replace('</thead>\n<tr>', f'</thead>\n<tr {attr}>')
        data = sample(page=page)
        assert data["meta"]["partial"] and data["meta"]["returned"] == 2
        assert "model X" in data["meta"]["skipped"][0]
    for old, new in (("11 November 2024", "31 November 2024"), ("11 November 2024", "9 December 2024"),
                     ("Alerts/Sample%20.asp", "https://example.invalid/x.asp"), ("Monitoring", ""),
                     ("<td>Medicine</td>", ""), ("<em>Sample</em>", "<del>Sample</del>")):
        bad = PAGE.replace(old, new, 1)
        data = sample(page=bad)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "Update" in data["meta"]["skipped"][0] and data["meta"]["returned"] == 2
        assert sample("--find", "Update", page=bad)["error"]["code"] == 6
    assert sample()["meta"]["index_age_days"] > 0
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="25"), 4)):
        failure = sample(page=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "25"


def check_empty():
    empty = PAGE.split("</thead>")[0] + "</thead></table>" + PAGE.split("</table>", 1)[1]
    for content in ("", "<tbody></tbody>"):
        data = sample(page=empty.replace("</table>", content + "</table>"))
        assert data["results"] == [] and "None listed" in data["meta"]["note"]
    assert sample(page=empty.replace("</html>", "Service unavailable</html>"))["error"]["code"] == 6
    detached = empty.replace("</table>", "</table><table><tr><td>Lost</td></tr></table>")
    assert sample(page=detached)["error"]["code"] == 6
    for content in ("Error", "<tbody>", "<td>Lost</td>"):
        assert sample(page=empty.replace("</table>", content + "</table>"))["error"]["code"] == 6


def check_redirects():
    url = cli.URL
    equivalent = url + "/"
    body = PAGE
    for final, code in ((equivalent, 0), (cli.ARCHIVE, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            data = cli.lookup([])
            assert data.get("error", {}).get("code", 0) == code
            assert bool(data["results"]) == (code == 0)


if __name__ == "__main__":
    check_inert_topic()
    check_availability()
    check_index_boundary()
    check_search()
    check_logo()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    tests()
    raise SystemExit(run_contract_test(ROOT))
