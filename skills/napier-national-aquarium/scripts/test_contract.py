#!/usr/bin/env python3
"""Check both views of the price and keeper listings offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "tests" / "fixtures"
CARDS = (FOLDER / "cards.html").read_text(encoding="utf-8")
MOBILE = CARDS.replace("Adults<br>", "Adults<br> -").replace("HB Locals - $27", "HB Locals $27")
TALKS = (FOLDER / "talks.html").read_text(encoding="utf-8")
VISIT = f"""<html>National Aquarium of New Zealand
<h2>Opening Hours</h2><p>9.00am - 5.00pm</p><p>Last entry at 4.30pm</p>
<p>Open Daily (except Christmas Day)</p><h2>Ticket Prices</h2>
<div id="hm_price">{CARDS}</div><a href="{cli.LOCAL}">Local</a>
<div id="myCarouselPrice">{MOBILE}<ol class="carousel-indicators"></ol></div>
{TALKS}{TALKS}<div id="element-1">
<h3><strong> Address</strong></h3><p>Example Parade, Napier</p>
<h3><strong>Parking </strong></h3><p>Free off-street parking.</p><p>(<em>2hr limit)</em></p>
<h4>Parking</h4><p>Two spaces near the entrance.</p>
<h4>Wheelchair Access</h4><p>Lift and loan wheelchairs.</p>
<p>To enter the facility children under 14 need a caregiver aged 15 or older.</p>
</div></html>"""
LOCAL = """<html>National Aquarium of New Zealand<div class="page_content">
<p>Hawke's Bay residents from Waipukurau to Wairoa</p>
<p>Bring proof of address and photo identification.</p>
<p>Sales in-person, not available to purchase online.</p></div></html>"""


def invoke(visit=VISIT, local=LOCAL, code=0, args=()):
    with patch.object(cli, "fetch_text", side_effect=[visit, local]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def fixtures():
    data = invoke()
    row, = data["results"]
    assert not data["meta"]["partial"]
    assert row["address"] == "Example Parade, Napier"
    assert row["parking"] == "Free off-street parking. (2hr limit)"
    assert "Two spaces" in row["accessible_parking"] and "Lift" in row["wheelchair_access"]
    assert "under 14" in row["child_supervision"] and "15 or older" in row["child_supervision"]
    baby, kids, students, adults, seniors, family = row["admission"]
    assert baby["standard"] == "Free" and baby["hb_locals"] is None
    assert kids["hb_locals"] == "$13.00" and students["conditions"] == "ID required"
    assert adults["standard"] == "$31.50" and adults["hb_locals"] == "$27.00"
    assert seniors["hb_locals"] == "$20" and family["conditions"] == "2x adults / 2x kids"
    assert "Christmas Day" in row["hours"] and "4.30pm" in row["hours"]
    assert row["keeper_talks"][1]["times"] == ["9.30 am", "1.30 pm", "3.30 pm"]
    assert row["local_rates"]["source_url"] == cli.LOCAL and "in-person" in row["local_rates"]["conditions"]


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    assert audit["ok"], audit
    fixtures()
    invoke(args=["--unknown"], code=2)
    rule = next(line for line in VISIT.splitlines() if "caregiver" in line)
    for hidden in ("<!--" + rule + "-->", "<script>" + rule + "</script>"):
        data = invoke(VISIT.replace(rule, hidden))
        assert data["results"][0]["child_supervision"] is None
        assert "child_supervision" in data["meta"]["skipped"][0]
    missing_address = invoke(VISIT.replace("Example Parade, Napier", "Phone 06 000 0000"))
    assert missing_address["results"][0]["address"] is None
    assert "address" in missing_address["meta"]["skipped"][0]
    invoke(local="<!--" + LOCAL + "-->", code=6)
    for old, new, name in (("$17.00", "", "Kids"), ("HB Locals - $75", "", "Family Pass"),
                           ("3-14", "", "Kids"), ("Free entry.", "", "Babies & Toddlers"),
                           ("9.30 am", "", "Little Penguins Feeding"), ("$31.50", "$30.50", "Adults"),
                           ("1.30 pm", "1.00 pm", "Little Penguins Feeding"),
                           ("<p>10 am</p>", "", "Reef Fish Feeding")):
        for count in (1, -1) if not new else (1,):
            data = invoke(VISIT.replace(old, new, count))
            meta, row = data["meta"], data["results"][0]
            assert meta["partial"] and meta["skipped_count"] == 1 and name in meta["skipped"][0]
            assert name not in [r["category"] for r in row["admission"]] + [r["talk"] for r in row["keeper_talks"]]
            assert meta["admission_categories"] + meta["keeper_talks"] == 8
    missing = invoke(VISIT.replace("Wheelchair Access", "Other"))
    assert missing["results"][0]["wheelchair_access"] is None
    assert "wheelchair_access" in missing["meta"]["skipped"][0]
    with patch.object(cli, "lookup", return_value=missing), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "wheelchair_access" in out.getvalue()
    assert "under 14" in out.getvalue() and "2hr limit" in out.getvalue()
    variant = LOCAL.replace("Hawke's", "Hawke’s").replace("Wairoa", "Wairoā").replace("in-person", "in‑person")
    row, = invoke(VISIT.replace(" - ", " – ").replace("3-14", "3–14"), variant)["results"]
    assert "Wairoā" in row["local_rates"]["conditions"] and row["admission"][1]["conditions"] == "3–14 years"
    for old in ("4.30pm", "</html>", "keeper_tab_heading", "hm_free"):
        invoke(VISIT.replace(old, ""), code=6)
    invoke(VISIT.replace("</html>", '<a rel="next"></a></html>'), code=6)
    invoke(VISIT.replace("Adults", "Other", 1), code=6)
    invoke(VISIT.replace(" am", " ?").replace(" pm", " ?"), code=6)
    invoke("", code=6)
    invoke(local=LOCAL.replace("</html>", "<link rel='alternate next'></html>"), code=6)
    for target, code in ((cli.LOCAL.rstrip("/"), 0), (cli.VISIT, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (VISIT.encode(), "text/html", cli.VISIT), (LOCAL.encode(), "text/html", target)]):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code
    invoke(local=LOCAL.replace("photo identification", ""), code=6)
    invoke(cli.nzfetch.Blocked("403"), code=4)
    invoke(local=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(local=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20" and limited["meta"]["source_url"] == cli.LOCAL
    print(json.dumps(audit))
