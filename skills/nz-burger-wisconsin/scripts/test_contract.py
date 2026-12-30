#!/usr/bin/env python3
"""Exercise branch boundaries, split shifts and closure text offline."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/locations.html").read_text(encoding="utf-8")

    def run(query="Test", code=0, page=source, skipped=None, listed=2):
        output = io.StringIO()
        with patch.object(cli, "AREAS", {"hawke's bay", "wellington"}), \
                patch.object(cli, "fetch_reply", side_effect=[page]), redirect_stdout(output):
            actual = cli.main([query, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == listed
        assert info["paging_complete"] and info["latest_data"] is None and info["warning"]
        assert info["partial"] == bool(skipped)
        assert info["skipped_branches"] == (skipped or [])
        assert info["skipped"] == len(skipped or [])
        if not listed:
            assert "listed" in info["warning"]
        return data["results"]

    card = r'<div class="sqs-html-content".*?</a>\s*</p></div>.*?</a>'
    blank = re.sub(card, "", source, flags=re.S)
    mixed = re.sub(card, "", source, count=1, flags=re.S)
    with patch.object(cli, "AREAS", {"hawke's bay", "wellington"}), \
            patch.object(cli, "fetch_reply", return_value=mixed):
        data = cli.lookup(["Sample Town"])
        assert len(data["results"]) == 1 and data["meta"]["partial"]
        assert "Could not verify branches in HAWKE’S BAY" in data["meta"]["warning"]
        assert cli.lookup(["hawke"])["error"]["code"] == 6
    run(page=blank.replace("</html>", "<a rel='next'></a></html>"), code=6)
    run(page=blank, code=6)
    hidden = re.sub(card, r"<!--\g<0>-->", source, flags=re.S)
    run(page=hidden, code=6)
    run(page=blank.replace("<h1>WELLINGTON</h1>", ""), code=6)
    for continuation in ("1 January 2027", "1 & 2 January 2027", "Good Friday", "2 April"):
        holiday = source.replace("26 December", "26 December<br>" + continuation)
        assert run(page=holiday)[0]["hours_text"][:2] == ["Closed 25 & 26 December", continuation]

    first, second = run("Sample Town")
    suburb = source.replace("TĒST", "MT TĒST").replace("1 Test Lane", "1 Test Rd")
    assert run("Mount–Test", page=suburb)[0]["branch"] == "MT TĒST"
    assert run("Test Road", page=suburb)[0]["address"] == "1 Test Rd, Sample Town"
    assert run("Test Rd.", page=source.replace("1 Test Lane", "1 Test Road"))[0]["branch"] == "TĒST"
    # A substring ending in 'rd' can be part of a longer word.
    oxford = source.replace("Test Lane", "Oxford Street")
    assert run("rd Street", page=oxford)[0]["branch"] == "TĒST"
    for bad in (source.replace("Order from", "Link"), source.replace("Test Lane", "Test L\ufffdne")):
        assert run("Sample Town", page=bad, skipped=["TĒST"]) == [second]
    assert run("Sample Town", page=source.replace("TĒST", ""), skipped=["HAWKE’S BAY card 1"]) == [second]
    duplicate = re.sub(card, r"\g<0>\g<0>", source, count=1, flags=re.S)
    assert run("Sample Town", page=duplicate, listed=3, skipped=["TĒST", "TĒST"]) == [second]
    assert run("hawke's") == [first] and first["branch"] == "TĒST"
    assert first["hours_text"] == ["Closed 25 & 26 December", "Monday 5pm - 9pm",
                                   "Tuesday 11am - 2pm, 5pm - 9pm"]
    assert first["address"] == "1 Test Lane, Sample Town" and first["phone"] == "00 000 0000"
    assert run("Wellington") == [second] and second["address"].startswith("Shop 1,")
    for final, code in ((cli.SOURCE + "/", 0), ("https://" + cli.HOST + "/", 6)):
        with patch.object(cli, "AREAS", {"hawke's bay", "wellington"}), patch.object(
                cli.nzfetch, "fetch_bytes", return_value=(source.encode(), "text/html", final)):
            assert cli.lookup(["Sample Town"]).get("error", {}).get("code", 0) == code
    run("unknown", 2)
    run(" ", 2)
    for old, new in (("</html>", ""), ("<h1>WELLINGTON</h1>", ""), ("tel:00", "tel:11"),
                     ("<h3>Example", "<h3>TĒST"), ("<strong>", ""), ("Order from", "Link"),
                     ("1 Test Lane", "Missing"), ("<h3>", "<h4>"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        run("hawke", code=6, page=source.replace(old, new, 1))
    assert run("Sample Town", page=source.replace("tel:", "", 1), skipped=["TĒST"]) == [second]
    broken = source.replace("Sunday 12pm - 9pm", "1 January 2027")
    assert run("Sample Town", page=broken, skipped=["Example"]) == [first]
    assert "Example" in run("Example", 6, broken)["message"]
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("location_cards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
