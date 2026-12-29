#!/usr/bin/env python3
"""Audit the CLI and check table failures offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, call, fixture
from contract_test import audit_skill


def check_options():
    card = """<div data-scroll-row-scroll="">
    <div><p>1 min walk from terminal</p><p>Under 10 mins FREE</p><p>Stop &amp; Go</p>
    <p>Located near the terminal.</p><p>No payment needed if you exit within 10 minutes.</p></div>
    <div><p>3 min walk from terminal</p><p>Long stay plus</p><p>Entrance via Example Road.</p></div></div>"""
    d = SAMPLES["DRW"].replace("<h2>", card + "<h2>")
    with patch.object(cli, "fetch_page", return_value=d) as fetch:
        code, data = call("DRW", "--park", "Stōp and Go")
        assert code == 0 and data["meta"]["total_parks"] == 2
        park, = data["results"]
        assert park["car_park"] == "Stop & Go" and park["rates"] == [{"duration": "Under 10 mins", "price": "FREE"}]
        assert "boundary" in park["warnings"][0] and "within 10 minutes" in park["access_notes"][-1]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--airport", "DRW", "--park", "Stop & Go"]) == 0
            assert "Under 10 mins FREE" in out.getvalue() and "Located near the terminal." in out.getvalue()
        plus, stop = call("DRW")[1]["results"]
        assert stop == park and plus["access_notes"] == ["3 min walk from terminal", "Entrance via Example Road."]
        for bad in (d.replace("<p>Under", "<p hidden>Under"), d.replace("within 10", "within 15")):
            fetch.return_value = bad
            assert call("DRW", "--park", "stop")[0] == 6
            code, data = call("DRW")
            assert code == 0 and data["results"] == [plus] and data["meta"]["skipped_count"] == 1
            assert "Stop & Go" in data["meta"]["skipped"][0]
        # Formatting must never remove conditions from a free offer.
        fetch.return_value = d.replace("mins FREE", "mins FREE <strong>on Sundays only</strong>")
        assert call("DRW", "--park", "stop")[0] == 6
        assert call("DRW")[1]["meta"]["partial"]
        fetch.return_value = d.replace("10 mins", "<strong>10</strong> mins")
        assert call("DRW", "--park", "stop")[1]["results"] == [park]
        fetch.return_value = d.replace("<td>1 day", '<td colspan="2">1 day')
        code, data = call("DRW", "--park", "plus")
        assert code == 0 and len(data["results"][0]["rates"]) == 3 and "1 day" in data["meta"]["skipped"][0]
        fetch.return_value = d.replace("1 day", "tomorrow")
        assert "tomorrow" in call("DRW")[1]["meta"]["skipped"][0]
        a = SAMPLES["ASP"].replace("1-2 hrs", "1—2 hrs")
        info = """<div class="paragraph--type--parking-info"><h2>Short Term</h2>
        <div>Tagline</div><div>1 min</div><div hidden>Old</div><div>Access via Example Drive.</div></div>
        <div class="paragraph--type--parking-info"><h2>Long Term</h2><div>Tagline</div><div>3 min</div></div>"""
        fetch.return_value = a.replace("<h2>", info + "<h2>")
        code, data = call("ASP")
        park, = data["results"]
        assert code == 0 and park["access_notes"] == ["1 min", "Access via Example Drive."]
        assert park["rates"][2] == {"duration": "1—2 hrs", "price": "$10.00"}
        fetch.return_value = fetch.return_value.replace("via Example", "via <strong>Example</strong>")
        assert call("ASP")[1]["results"][0]["access_notes"] == park["access_notes"]


def checks():
    check_options()
    fixture()
    d, a = SAMPLES["DRW"], SAMPLES["ASP"]
    url = cli.SOURCES["DRW"][1]
    for final, code in ((url + "/", 0), (url + "/other", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(d.encode(), "text/html", final)):
            assert call("DRW")[0] == code
    with patch.object(cli, "fetch_page", return_value=d) as fetch:
        assert call("unknown")[0] == call("asp", "--park", " ")[0] == 2
        fetch.assert_not_called()
        assert call("drw", "--park", "absent")[0] == 2
        assert call("DRW", "--park", " LONG   STAY ")[0] == 0
        for bad in ("", a, d[:-8], d.replace("</html>", '<a REL = next href="?page=2">More</a></html>'),
                    d + '<a rel="next">', d.replace("drive-up", "online"),
                    d.replace("Cost", "Time"), d.replace("</tr>", "", 1), d.replace("Time", "Duration")):
            fetch.return_value = bad
            assert call("DRW")[0] == 6
        fetch.return_value = d.replace("$45.00", "45.00")
        assert "currency symbol" in call("DRW")[1]["results"][0]["warnings"][0]
        for bad in ("", "<del>$45.00</del>", "$NaN"):
            fetch.return_value = d.replace("$45.00", bad)
            code, data = call("DRW")
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert [r["price"] for r in data["results"][0]["rates"]] == ["$75.00", "$75.00", "$24.00"]
        for damaged in (a.replace("<td>$0.00", '<td style="text-decoration:line-through">$0.00'),
                        a.replace("<tr><td>Up to", '<tr style="text-decoration: LINE-THROUGH"><td>Up to'),
                        a.replace("<td>Up to", '<td style="text-decoration-line:line-through">Up to')):
            fetch.return_value = damaged
            code, data = call("ASP", "--park", "short")
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert "Up to 10 mins" in data["meta"]["skipped"][0]
            assert len(data["results"][0]["rates"]) == 5
            assert data["results"][0]["rates"][0]["price"] == "$7.00"
        fetch.return_value = a.replace("3-4 hrs", "1–2 hrs")
        code, data = call("ASP")
        assert not code and data["meta"]["skipped_count"] == 2
        assert [x["price"] for x in data["results"][0]["rates"]] == ["$0.00", "$7.00", "$28.00", "$26.00"]
        fetch.return_value = d.replace("<tr><td>Additional days</td><td>$24.00</td></tr>", "")
        assert call("DRW")[1]["meta"]["partial"]
        more = d[d.index("<button>"):d.index("</html>")].replace("plus", "other").replace("Cost", "Fee")
        fetch.return_value = d.replace("</html>", more + "</html>")
        code, data = call("DRW")
        assert not code and data["meta"]["partial"] and data["meta"]["total_parks"] == 2
        assert "other" in data["meta"]["skipped"][0] and call("DRW", "--park", "other")[0] == 6
        fetch.return_value = fetch.return_value.replace("stay other", "stāy other")
        assert call("DRW", "--park", "stay other")[0] == 6
        sibling = more.replace("Fee", "Cost")
        for opening, closing in (('<table style="text-decoration:line-through">', "</table>"),
                                 ("<del><table>", "</table></del>"),
                                 ("<strike><table>", "</table></strike>"),
                                 ('<div style="display: none"><table>', "</table></div>"),
                                 ("<table hidden>", "</table>"),
                                 ("<s><table>", "</table></s>")):
            damaged = d.replace("<table>", opening).replace("</table>", closing)
            fetch.return_value = damaged.replace("</html>", sibling + "</html>")
            code, data = call("DRW")
            assert code == 0 and data["meta"]["partial"], opening
            assert data["meta"]["skipped_count"] == 1 and "Long stay plus" in data["meta"]["skipped"][0]
            assert [r["car_park"] for r in data["results"]] == ["Long stay other"]
            assert call("DRW", "--park", "plus")[0] == 6
        fetch.return_value = d.replace("<table>", "<del>Old rate</del><table>")
        assert not call("DRW")[1]["meta"]["partial"]
        fetch.return_value = a.replace("<tbody>", '<tbody style="text-decoration: line-through">')
        assert call("ASP")[0] == 6
        fetch.return_value = a.replace("<td>$0.00", "<td hidden>$0.00")
        code, data = call("ASP")
        assert code == 0 and data["meta"]["skipped_count"] == 1 and len(data["results"][0]["rates"]) == 5
        for damaged in ("", "Long st\ufffdy plus", "<del>Long stay plus</del>"):
            fetch.return_value = d.replace("Long stay plus", damaged).replace("</html>", more.replace("Fee", "Cost") + "</html>")
            for args in ([], ["--park", "other"]):
                code, data = call("DRW", *args)
                assert not code and data["meta"]["partial"]
                assert data["meta"]["total_parks"] == 2 and data["meta"]["skipped_count"] == 1
                assert data["results"][0]["car_park"] == "Long stay other"
            assert call("DRW", "--park", "plus")[0] == 6
        fetch.return_value = a.replace("<h3>", '<h3 style="text-decoration:line-through">')
        assert call("ASP")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        assert call("ASP")[1]["error"]["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert call("DRW")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert call("ASP")[0] == 5


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("nt_airport_rates")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
