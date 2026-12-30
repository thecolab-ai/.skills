#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from contextlib import redirect_stdout
import io
from pathlib import Path
from unittest.mock import patch

import cli

from smoke_test import FIXTURES, check_fixtures, invoke
from contract_test import run_contract_test


def check_conditions():
    dcc = (FIXTURES / "dunedin.html").read_text()
    dcc = dcc.replace("&rsquo;", "'").replace("Residents' parking", "Residents’ parking")
    dcc = dcc.replace("<h4>Fees conditions</h4>", "<h4>Fees conditions</h4><p>Payment within 8 days.</p>")
    data = invoke(["dunedin"], dcc)
    assert len(data["results"]) == 5 and "Payment within 8 days." in data["meta"]["conditions"]
    split = dcc.replace("<h4>Refunds", "<p>Late applications lapse.</p><h4>Refunds")
    assert "Late applications lapse." in invoke(["dunedin"], split)["meta"]["conditions"]
    no_refund = invoke(["dunedin"], split.split("<h4>Refunds")[0] + "</html>")
    assert no_refund["results"] == data["results"][:-1] and no_refund["meta"]["partial"]
    invoke(["dunedin"], dcc.replace("<p>Payment", "<p hidden>Payment"), code=6)

    at = (FIXTURES / "auckland.html").read_text()
    zone = (FIXTURES / "zone.html").read_text()
    commented = zone.replace("<h2>Eligible", "<!--<p>Permit applications are closed.</p>--><h2>Eligible")
    assert invoke(["auckland", "--zone", "River Park"], at, commented)["meta"]["permit_application_notes"] == []
    invoke(["auckland"], at.replace("</html>", '<a href="?page=2">Next</a></html>'), code=6)
    bay = zone.replace("River Park", "Saint Mary's Bay").replace(" annual renewal", "’s annual renewal", 1)
    bay = bay.replace("<h2>Eligible", "<ul><li>Permit applications are closed.</li>"
                      "<li>Coupon applications are open.</li></ul><h2>Eligible")
    meta = invoke(["auckland", "--zone", "St. Māry’s–Bay"], at, bay)["meta"]
    assert meta["annual_renewal"] == "1 May" and meta["permit_application_notes"] == ["Permit applications are closed."]
    with patch.object(cli, "lookup", return_value={"meta": meta, "results": []}), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["auckland", "--zone", "St Marys Bay"]) == 0
    assert "availability unverified" in out.getvalue() and "Permit applications are closed." in out.getvalue()
    at = at.replace("River Park", "Mount Eden Central").replace("river-park", "mount-eden-central")
    zone = zone.replace("River Park", "Mount Eden Central").replace("Applications open", "Permit applications open")
    meta = invoke(["auckland", "--zone", "Mt Eden Central"], at, zone)["meta"]
    assert meta["zone"] == "Mount Eden Central" and meta["permit_application_notes"] == [
        "Permit applications open before the annual renewal date."]


if __name__ == "__main__":
    check_conditions()
    at = (FIXTURES / "auckland.html").read_text()
    invoke(["auckland", "--zone", "River Park"], at.replace("<li>", "<li hidden>", 1), code=6)
    missing = at[:at.index("<li>")] + at[at.index("</ul>"):]
    invoke(["auckland", "--zone", "River Park"], missing, code=6)
    partial = invoke(["auckland"], missing)
    assert partial["meta"]["partial"] and partial["results"][0]["fee_nzd"] == "$12"
    at = at.replace("</ul>", '<li><a href="/river-park-resident-parking/">River-Park</a></li></ul>', 1)
    page = (FIXTURES / "zone.html").read_text()
    current = cli.SOURCES["auckland"][1] + "/arch-hill-resident-parking"
    old = current.replace("/driving-and-parking/", "/driving-parking/") + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", current)):
        assert cli.fetch(old) == page
    data = invoke(["auckland", "--zone", "River Park"], at, page, page)
    assert len(data["meta"]["renewals"]) == 2
    assert cli.normalise("Saint Máry’s–Bay") == cli.normalise("St Marys Bay")
    assert cli.slug_name("St Mary’s Bay") == "st mary's bay"
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
