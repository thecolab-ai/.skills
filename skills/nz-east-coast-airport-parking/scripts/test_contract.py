#!/usr/bin/env python3
"""Offline checks for parking bands, cap conditions and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIX = SKILL / "tests/fixtures"
NPE = (FIX / "napier.html").read_text(encoding="utf-8")
GIS = (FIX / "gisborne.html").read_text(encoding="utf-8")
BANDS = ["21 to 40 minutes", "41 to 60 minutes", "1 to 2 hours", "2 to 3 hours", "3 to 12 hours", "12 to 24 hours"]
GIS = GIS.replace("<!-- intermediate -->", "".join(
    f'<tr><td><span class="parking-fee__title">{b}</span></td><td><span class="parking-fee__fee">$4.50</span></td></tr>'
    for b in BANDS))


def invoke(name, response):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[response]), redirect_stdout(out):
        code = cli.main([name, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke("napier", NPE)
    meta = data["meta"]
    assert code == 0 and meta["page_modified"].startswith("2024-01") and meta["effective_date"] is None
    assert "unknown" in meta["note"] and meta["total"] == 10 and "surcharge" in meta["conditions"][4]
    assert data["results"][7] == {"car_park": "Main/All day", "band": "Daily maximum. (days 1 to 5)", "fee": "$22.75"}
    assert data["results"][8]["fee"] == "N/A"
    for old in ("$22.75", "surcharge", "Main/All day", "2 hours", "Pay Station", "Day 6", "N/A", "Hourly rate"):
        assert invoke("napier", NPE.replace(old, "", 1))[0] == 6, old
    assert invoke("napier", NPE.replace("2024", "2099"))[0] == 6
    code, data = invoke("gisborne", GIS)
    meta = data["meta"]
    assert code == 0 and meta["total"] == 8 and meta["page_modified"] is None
    assert data["results"][-1]["fee"] == "$8/day" and "$80.00" in meta["conditions"][1]
    for old in ("$4.50", "FREE", "/day", "GST", "</tr>", "21 to 40", "first 20", "prior arrangement"):
        assert invoke("gisborne", GIS.replace(old, "", 1))[0] == 6, old
    for bad in ("", GIS[:-12], GIS + '<a rel="next">Next</a>',
                GIS.replace("</html>", '<a class="next" href="/more">2</a></html>')):
        assert invoke("gisborne", bad)[0] == 6
    assert invoke("missing", GIS)[0] == 2
    assert invoke("napier", cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke("gisborne", cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke("napier", cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
