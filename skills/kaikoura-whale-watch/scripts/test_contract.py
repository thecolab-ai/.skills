#!/usr/bin/env python3
"""Offline command and source contracts."""
from contextlib import redirect_stdout
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import FAQ, SAMPLES, check_fixture, invoke, replies

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def fare_checks(fetch, page):
    for bad, label, amount in (
        (page.replace("$60 NZD", "<del>$60 NZD</del>"), "Child (3yrs-15yrs)", 185),
        (page.replace("Adult", "Unknown"), "Unknown", 60),
        (page.replace("$185 NZD", "TBC"), "Adult", 60),
        (page.replace("<td>$60 NZD</td>", ""), "Child (3yrs-15yrs)", 185),
        (page.replace("$60 NZD", "$0 NZD"), "Child (3yrs-15yrs)", 185),
    ):
        fetch.side_effect = replies("ocean", bad)
        code, data = invoke("ocean")
        meta = data["meta"]
        assert not code and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["passenger"] == label and meta["total"] == 2
        assert [f["fare_nzd"] for f in data["results"]] == [amount]
    child_only = re.sub("<tr><td>Adult.*?</tr>", "", page)
    fetch.side_effect = replies("ocean", child_only)
    code, data = invoke("ocean")
    assert not code and data["meta"]["missing_passengers"] == ["Adult"]
    assert data["meta"]["partial"] and not data["meta"]["fare_notes"]
    duplicate = page.replace("</tbody>", "<tr><td>Adult</td><td>$50 NZD</td></tr></tbody>")
    fetch.side_effect = replies("ocean", duplicate)
    code, data = invoke("ocean")
    assert not code and data["meta"]["skipped_count"] == 2 and data["results"][0]["fare_nzd"] == 60
    fetch.side_effect = replies("ocean", page.replace("Adult", "Youth").replace("Child", "Teen"))
    assert invoke("ocean")[0] == 6


def faq_checks(fetch, page):
    extra = """Individual food packs for pre-booked passengers. Example note.
    Because the food packs are prepared early, check-in upgrades are excluded.
    No charge applies to changes. No booking fee applies. No credit card fees apply.
    No refunds will be given without cancellation 24 hours before check-in.
    If your tour does not see a whale, we refund 70% of the fare."""
    faq = FAQ.replace("Captain's", "Captain’s").replace("Food", "Food " + extra)
    vip = (SAMPLES / "vip.html").read_text().replace("Captain's", "Captain’s")
    fetch.side_effect = replies("vip", vip, faq)
    code, data = invoke("VĪP Captain’s–Cabin")
    assert not code and data["results"][0]["fare_nzd"] == 265
    notes = data["meta"]["fare_notes"]
    assert "24 hours" in notes["cancellation"] and "70%" in notes["no_whale_refund"]
    assert "credit card" in notes["fees"] and "upgrades" in notes["food"]
    assert "Example note" not in notes["food"]
    allergy = "Please advise us of any food allergies."
    updated = faq.replace("Example note.", allergy).replace("70%", "72.5%")
    fetch.side_effect = replies("vip", vip, updated)
    notes = invoke("vip")[1]["meta"]["fare_notes"]
    assert allergy in notes["food"] and "72.5% of the fare." in notes["no_whale_refund"]
    conflict = updated + " If your Whale Watch tour does not see a whale , we will refund 80% of your fare."
    fetch.side_effect = replies("vip", vip, conflict)
    assert "no_whale_refund" not in invoke("vip")[1]["meta"]["fare_notes"]
    fetch.side_effect = replies("vip", vip, conflict.replace("80%", "72.5%"))
    assert "72.5%" in invoke("vip")[1]["meta"]["fare_notes"]["no_whale_refund"]
    fetch.side_effect = replies("vip", vip, faq.replace("24 hours", "1.5 days"))
    assert "1.5 days before check-in." in invoke("vip")[1]["meta"]["fare_notes"]["cancellation"]
    fetch.side_effect = replies("vip", vip, faq)
    out = io.StringIO()
    with redirect_stdout(out):
        assert cli.main(["vip"]) == 0
    assert "1 fare in NZD" in out.getvalue() and "70%" in out.getvalue()
    fetch.side_effect = replies("ocean", page.replace("3yrs-15yrs", "3yrs–15yrs"), faq)
    code, data = invoke("Ocean Cabin")
    assert not code and len(data["results"]) == 2 and "food" not in data["meta"]["fare_notes"]


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        page = (SAMPLES / "ocean.html").read_text()
        fetch.side_effect = replies("ocean", page, final=cli.FAQ.rstrip("/"))
        now.return_value = datetime(2027, 10, 1)
        code, data = invoke("ocean")
        assert code == 0 and data["results"] and "Expired fares" in data["meta"]["notice"]
        fetch.side_effect = replies("ocean", page, final=cli.BASE)
        assert invoke("ocean")[0] == 6
        fetch.side_effect = replies("ocean", page.replace("</html>", '<a href="?page=2">2</a>' + "</html>"))
        assert invoke("ocean")[0] == 6
        fetch.side_effect = replies("ocean", page, FAQ.replace("</html>", '<a href="/page/2/">Next</a></html>'))
        assert invoke("ocean")[0] == 6
        fetch.side_effect = replies("ocean", re.sub("<tr><td>.*?</tr>", "", page))
        code, data = invoke("ocean")
        assert code == 0 and not data["results"] and data["meta"]["partial"]
        assert "No cabin fares listed" in data["meta"]["notice"] and data["meta"]["times_and_check_in"]
        fare_checks(fetch, page)
        faq_checks(fetch, page)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
