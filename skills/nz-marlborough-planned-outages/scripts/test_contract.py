#!/usr/bin/env python3
"""Offline checks of the outage table: dates, times, empty lists, odd rows and failures."""
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402

PAGE = saved("page.html")
ROWS = re.findall(r"<tr class=\"table-row.*?</tr>\n", PAGE, re.S)


def page(*rows, extra=""):
    return {cli.URL: PAGE.replace("".join(ROWS), "".join(rows)).replace("</body>", extra + "</body>")}


def row(*cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def check():
    whole = {cli.URL: PAGE}
    data = ask(whole, "planned")
    assert data["meta"]["total"] == 10 and data["meta"]["latest_data"] == "2027-01-14" and not data["meta"]["partial"]
    first = data["results"][0]
    assert (first["date"], first["start"], first["end"]) == (
        "2027-01-07", "2027-01-07T08:30:00+13:00", "2027-01-07T18:00:00+13:00")
    assert first["customers_affected"] == 32 and first["reference"] == "6006" and first["area"] == "Witherlea"
    assert "6006" in ask(whole, "planned", "--match", "Wither Rd", text=True)

    # Names match whole words, and short forms match the full ones.
    assert [r["reference"] for r in ask(whole, "planned", "--match", "SH 6")["results"]] == ["5713"]
    assert ask(whole, "planned", "--match", "Ward")["meta"]["total"] == 1
    assert ask(whole, "planned", "--match", "ward", "--match", "SEDDON")["meta"]["total"] == 3
    none = ask(whole, "planned", "--match", "Picton")
    assert none["results"] == [] and "does not prove" in str(none["meta"]["notes"]) and "Rapaura" in none["meta"]["areas_on_page"]
    assert ask(whole, "planned", "--from", "2027-01-12", "--to", "2027-01-13")["meta"]["total"] == 3
    ask(whole, "planned", "--match", " , ", code=2)
    ask(whole, "planned", "--to", "2026-12-01", code=2)
    ask(whole, "planned", "--from", "2027-02-30", code=2)

    # Outages that are over are left out, and a list with nothing newer is called stale.
    assert ask(whole, "planned", today="2027-01-13")["meta"]["total"] == 4
    old = ask(whole, "planned", today="2027-02-01")
    assert old["results"] == [] and "STALE" in str(old["meta"]["notes"])

    # Empty: the headings are there and every row is blank, or there is no row.
    for rows in ((ROWS[3],), ()):
        empty = ask(page(*rows), "planned")
        assert empty["results"] == [] and not empty["meta"]["partial"] and "latest_data" not in empty["meta"]
        assert "no outages in it" in str(empty["meta"]["notes"])
    assert "No planned outages are listed." in ask(page(ROWS[3]), "planned", text=True)
    ask(page(ROWS[3], extra="<p>Unable to load the outage list. Please try again.</p>"), "planned", code=6)
    ask({cli.URL: PAGE.replace("Area:", "Suburb:")}, "planned", code=6)
    ask({cli.URL: PAGE.replace("<table", "<div").replace("</table>", "</div>")}, "planned", code=6)
    ask({cli.URL: PAGE[:PAGE.index("</table>")]}, "planned", code=6)

    # One odd row is named and the rest are still returned.
    wrong_day = row("Friday 14th January", "Ward", "Taimate Road", "9:00am-1:00pm", "5", "1", "Work")
    short = row("Friday 15th January", "Ward")
    some = ask(page(ROWS[0], wrong_day, short), "planned")
    assert some["meta"]["total"] == 1 and some["meta"]["partial"] and some["meta"]["skipped_count"] == 2
    assert "Taimate Road" in some["meta"]["skipped"][0]
    assert "PARTIAL: 2" in ask(page(ROWS[0], wrong_day, short), "planned", text=True)
    ask(page(wrong_day), "planned", code=6)

    # Unusual times and counts keep the printed words.
    odd = ask(page(row("Friday 15th January", "Ward", "", "9am-11am &amp; 1pm-2pm", "TBC", "", "")), "planned")
    assert odd["results"][0]["start"] is None and odd["results"][0]["customers_affected"] is None
    assert odd["results"][0]["customers_printed"] == "TBC" and "time_printed" in str(odd["meta"]["notes"])
    # An overnight outage is still listed after midnight, until the day it ends is over.
    night = page(row("Friday 15th January", "Ward", "Taimate Road", "11pm-5am", "5", "7", "Work"))
    after_midnight = ask(night, "planned", today="2027-01-16")
    assert after_midnight["meta"]["total"] == 1 and "STALE" not in str(after_midnight["meta"]["notes"])
    assert ask(night, "planned", today="2027-01-17")["results"] == []
    day = date(2027, 4, 3)
    assert cli.window("11pm – 5am", day) == ("2027-04-03T23:00:00+13:00", "2027-04-04T05:00:00+12:00")
    assert cli.window("8:30am-6:00am", day) == (None, None) and cli.window("13:30pm-2pm", day) == (None, None)
    assert cli.which_date("Thursday 31st December", date(2027, 1, 2)) == date(2026, 12, 31)
    network_errors(whole, "planned")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
