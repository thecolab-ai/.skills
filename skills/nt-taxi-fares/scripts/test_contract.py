#!/usr/bin/env python3
"""Synthetic amounts in trimmed accordion tables. No network."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
F = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())


def panel(area, prepaid):
    tennant = area == "Tennant Creek"
    title = f'<h3 class="card-header mt-1"><a>{area}</a></h3>'
    header = F["prepaid_header" if prepaid else "rate_header"]
    if tennant:
        header = header[:header.rindex("<th>")] + "</tr>"
    if prepaid:
        row = F["estimate"].replace("<td>$15</td>", "") if tennant else F["estimate"]
        rows = "".join(row.replace("10km", f"{i}km") for i in range(5, 41, 5))
    else:
        night = F["rate"].replace("6am to 6pm", "6pm to 6am<br>All day Saturday, Sunday and public holidays")
        if tennant:
            night = night[:night.rindex("<td>")] + "</tr>"
            night = night.replace("$1.23", "$1.23 per km")
        rows = (F["trip"] if tennant else F["rate"]) + night
    special = ""
    if not prepaid and area in ("Tennant Creek", "Nhulunbuy (Gove)"):
        special = f"In {area} special journeys are charged at: $45 for the first hour $21 for each following hour or part of that."
    return title + "<table><thead>" + header + "</thead><tbody>" + rows + "</tbody></table>" + special


PAGE = """<html><meta name="dcterms.modified" content="2026-04-04 12:00:00" />
<h2>Taxi fares</h2>Example maximum set fare
<h3>High occupancy rate</h3>5 or more people / more than 5 passengers / public holidays
Read about the flagfall. Rates are current as of 2 April 2026.
""" + "".join(panel(a, False) for a in cli.AREAS) + """
<h2>Prepaid fares</h2><p>Taxi drivers can request an estimated taxi fare between 9pm and 9am, 7 days.</p>
""" + "".join(panel(a, True) for a in cli.AREAS) + """
<h3>Other fees, conditions and exemptions</h3>
<ul><li>Exit charge not part of the metered taxi fare</li><li>2.5% surcharge</li>
<li>$4 cleaning fee</li><li>Transport Subsidy Scheme prepay exception</li></ul></html>"""


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, tzinfo=tz)


def check(*args, page=PAGE, code=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        data = cli.lookup(args)
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    return data


def checks():
    meta = check()["meta"]
    assert meta["returned"] == 50 and meta["rates_as_of"] == "2026-04-02" and not meta["partial"]
    assert meta["latest_data"] == "2026-04-04" and meta["prepaid_as_of"] is None
    trip, night = check("--area", "Tennant", "--section", "rates")["results"]
    assert trip["rate"] == "$16.20 per trip" and trip["flagfall"] == "N/A" and night["rate"] == "$1.23 per km"
    assert night["high_occupancy"] is None and "$45" in night["special_journeys"]
    assert check("--area", "Creek", "--section", "prepaid")["results"][1]["five_or_more"] is None
    assert check("--area", "GOVE")["results"][3]["up_to_4"] == "$11.5"
    assert check("--area", "Palmerston")["results"][0]["high_occupancy"].endswith("$1.45 per km")
    for term in ("", "a", "Adelaide"):
        check("--area", term, code=2)
    check("--page", "2", code=2)
    check("--section", "flat", code=2)
    for old, new in (("2 April 2026", "2 April 2023"), ("2 April 2026", "5 April 2026"),
                     ("</html>", ""), ("</html>", "<a rel='next'></a></html>"),
                     ("2.5% surcharge", "fee"), ("9pm", "20pm"), ("$4 cleaning", "cleaning")):
        check(page=PAGE.replace(old, new), code=6)
    for bad in ("$1.00 per km", "<del>$1.23</del>", "", "$1.234"):
        r = check(page=PAGE.replace("$1.23", bad, 1))
        assert r["meta"]["partial"] and len(r["results"]) == 49
    for bad in (F["estimate"] * 2, "", "<!--" + F["estimate"] + "-->", F["estimate"].replace("<tr>", "<tr hidden>")):
        r = check("--section", "prepaid", page=PAGE.replace(F["estimate"], bad, 1))
        assert r["meta"]["skipped_count"] == 1 and r["meta"]["issues"][-1]["label"] == "10km"
    for tag in ("table", "tbody", "thead"):
        altered = PAGE.replace(f"<{tag}>", f"<{tag} hidden>", 1)
        assert check(page=altered)["meta"]["skipped_count"] == 2
    changed = PAGE.replace("Flagfall", "Price", 1)
    assert check(page=changed)["meta"]["skipped_count"] == 2
    check("--area", "Darwin", "--section", "rates", page=changed, code=6)
    check(page=cli.nzfetch.Blocked("403"), code=4)
    check(page=cli.nzfetch.FetchError("timeout"), code=5)
    assert check(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
