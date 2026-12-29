#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from smoke_test import FILES, check_fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_answers():
    page = (FILES / "events.html").read_text()
    first = page.replace("Southbank, VIC", "Southbank , VIC")
    last = page.replace("1 - 1", "2 - 2").replace("06 May", "07 May").replace("05-06", "05-07")
    last = last.replace("Southbank, VIC", "Canberra, ACT")

    def read(*args, extra=()):
        with patch.object(cli, "fetch_text", side_effect=[first, last, *extra]):
            return invoke(*args)

    for query, location in (("ACT", "Canberra, ACT"), ("act", "Canberra, ACT"),
                            ("Southbank, VIC", "Southbank , VIC"), ("Southbank VIC", "Southbank , VIC"),
                            ("Sōuthbank—VIC", "Southbank , VIC")):
        code, data = read("--search", query)
        assert not code and [r["location"] for r in data["results"]] == [location]
    assert len(read("--search", "tactile")[1]["results"]) == 2
    assert len(read("--substring", "act")[1]["results"]) == 2
    assert len(read("--substring", "Sōuthbank ,")[1]["results"]) == 1
    assert read("--substring", " ")[0] == 2
    assert read("--substring", "act", "--search", "VIC")[0] == 2
    assert read("--search", ", ")[0] == 2

    detail = (FILES / "event.html").read_text().replace("Southbank, VIC", "Southbank , VIC")
    detail = detail.replace("</ul></section>", "<li>Cost: $17.20</li></ul>"
                            "<h2>Who is this for?</h2><p>Ages 6–12.</p><p>More information.</p></section>")
    event = ["--event", "2027-05-06/example"]
    for panel, expected in [
        ('<h3 class="card-title">Register</h3><p>Free for carers.</p><a>Register online</a>',
         "Register Free for carers. Register online"),
        ('<h2 class="card-title"> Register now </h2>', "Register now")
    ]:
        page_detail = detail.replace("</html>", "<div>" + panel + "</div></html>")
        row, = read(*event, extra=[page_detail])[1]["results"]
        assert row["registration_note"] == expected and row["booking_note"].startswith("Call")
        assert row["cost_notes"] == ["Cost: $17.20"] and row["audience_note"] == "Ages 6–12."
        assert row["timing_notes"] == ["May 6, tour at 6pm"]
        hidden = panel.replace('class="card-title"', 'hidden class="card-title"')
        assert read(*event, extra=[page_detail.replace(panel, hidden)])[0] == 6
        wrapped = page_detail.replace("<div>" + panel, "<div hidden>" + panel)
        assert read(*event, extra=[wrapped])[0] == 6
        out = io.StringIO()
        with patch.object(cli, "fetch_text", side_effect=[first, last, page_detail]), redirect_stdout(out):
            assert cli.main(event) == 0
        assert all(text in out.getvalue() for text in (expected, "Cost: $17.20", "Ages 6–12."))
        assert read(*event, extra=[page_detail.replace("</html>", panel + "</div></html>")])[0] == 6


if __name__ == "__main__":
    check_answers()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    page = (FILES / "events.html").read_text()
    blank = page.split("<div")[0].replace("1 - 1 of 2", "0 - 0 of 0") + "</html>"
    for bad in (blank, blank.replace("</html>", "<a rel='next'>Next</a></html>")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    last = page.replace("1 - 1", "2 - 2").replace("06 May", "07 May").replace("05-06", "05-07")
    commented = page.replace("<link ", "<!--<link ").replace("<h2>", "--><h2>")
    with patch.object(cli, "fetch_text", side_effect=[commented, last]):
        assert invoke()[0] == 6
    first = (page.encode(), "text/html", cli.URL + "/")
    for final, code in ((cli.URL + "/?page=1", 0), (cli.URL, 6), (cli.URL + "?page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, (last.encode(), "text/html", final)]):
            assert invoke()[0] == code
    with patch.object(cli, "fetch_text", side_effect=[page.replace("06 May", "36 May"), last]):
        assert invoke("--date", "2027-05-06")[0] == 6
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
