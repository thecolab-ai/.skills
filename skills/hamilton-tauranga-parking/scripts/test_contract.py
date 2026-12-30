#!/usr/bin/env python3
"""Offline parking, year, completeness and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
HAM = (SKILL / "tests/fixtures/hamilton.html").read_text(encoding="utf-8")
TGA = (SKILL / "tests/fixtures/tauranga.html").read_text(encoding="utf-8")


def invoke(reply, city="tauranga", day="2026-12-23", redirect=None):
    if isinstance(reply, str) and city in cli.SOURCES:
        reply = (reply.encode(), "text/html", redirect or cli.SOURCES[city][1])
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        clock.now.return_value = cli.datetime.fromisoformat(day)
        code = cli.main([city, "--json"])
        if clock.now.called:
            clock.now.assert_called_once_with(cli.NZ)
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["source_url"] == cli.SOURCES[city][1]
    return code, data


@patch.object(cli, "STREETS", 2)
@patch.object(cli, "FACILITIES", [(cli.FACILITIES[0][0], 2), cli.FACILITIES[2]])
def check_fixture():
    code, data = invoke(HAM, "hamilton")
    assert code == 0 and data["meta"]["total"] == 4 and "stale" in data["meta"]["warnings"][-1]
    hourly, streets, weekday, overnight = data["results"]
    assert hourly["rows"][0][1] == "Free" and streets["rows"][0][0] == "Memorial Drive - $4"
    assert "12.30am" in weekday["notes"] and "12.30pm" in overnight["rows"][1][1]
    assert "entire stay" in overnight["notes"]
    code, data = invoke(TGA)
    assert code == 0 and data["meta"]["latest_data"] == "1 July 2026"
    off, cbd, expanded, buildings = data["results"]
    assert "Haumaru" in off["notes"] and "3pm" in off["notes"]
    assert cbd["rows"][-1][1] == "$39.00" and expanded["rows"][-1][1] == "$10.00"
    assert buildings["rows"][-2] == ["8+ hours", "$16.00", "$18.50"]
    payments = HAM.replace("<p>surcharge</p>", "<p>A surcharge for PayWave and PayMyPark</p>"
                           "<p>Any applicable surcharges appear first</p><p>Council covers Touch n Go payments</p>")
    assert invoke(payments, "hamilton")[1]["meta"]["warnings"][2:5] == [
        "A surcharge for PayWave and PayMyPark", "Any applicable surcharges appear first",
        "Council covers Touch n Go payments"]
    assert invoke(TGA, redirect=cli.SOURCE_URL + "/error")[0] == 6
    for price in ("<del>$39.00</del>", '<span hidden>$39.00</span>', '<s>$39.00</s>'):
        code, partial = invoke(TGA.replace("$39.00", price))
        assert not code and partial["meta"]["skipped_count"] == 1
        assert partial["results"][1]["rows"] == cbd["rows"][:-1]
    for price in ("$4 $7", "<del>$4</del>"):
        code, partial = invoke(HAM.replace("Drive - $4", "Drive - " + price), "hamilton")
        assert not code and partial["meta"]["skipped_count"] == 1
        assert partial["results"][1]["rows"] == streets["rows"][1:]
        assert "$" not in partial["meta"]["skipped"][0]
    hidden = payments.replace("<p>Council covers", "<p hidden>Council covers")
    assert "Touch n Go" not in str(invoke(hidden, "hamilton")[1]["meta"]["warnings"])
    assert invoke(HAM.replace("$", "NZD").replace("Free", "TBC"), "hamilton")[0] == 6
    for old, label in (("$39.00", "CBD / 8+ hours"), ("Cliff Road - maximum daily charge", "row 2"),
                       ("<td>$18.50</td>", "casual / 8+ hours")):
        code, partial = invoke(TGA.replace(old, "", 1))
        assert not code and partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert label in partial["meta"]["skipped"][0] and partial["results"][2] == expanded
    for old, label in (("$6 per hour", "Hourly"), ("Memorial Drive - $4", "All-day parking / 1"),
                       ("$20", "More than 6 hours"), ("$5", "Overnight) / Rate"),
                       ("5pm - 12.30pm", "Overnight"), ("$3-$6 per day", "All-day parking")):
        code, partial = invoke(HAM.replace(old, "", 1) if old != "$5" else HAM.replace("<td>$5<", "<td><"), "hamilton")
        assert not code and partial["meta"]["skipped_count"] == 1
        assert label in partial["meta"]["skipped"][0] and label in partial["meta"]["warnings"][-1]
    for day in ("2026-06-30", "2027-07-01"):
        assert invoke(TGA, day=day)[0] == 6
    assert invoke(TGA, "missing")[0] == 2
    for old in ("</html>", "20 minutes or less", "Spring St", "2026/27"):
        assert invoke(TGA.replace(old, "", 1))[0] == 6, old
    for old in ("</html>", "entire stay", "Exit time", "colspan", "Operating hours"):
        assert invoke(HAM.replace(old, "", 1), "hamilton")[0] == 6, old
    for bad in ("", TGA + '<a rel="next">Next</a>', TGA.replace("$", "NZD")):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
