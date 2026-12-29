#!/usr/bin/env python3
"""Check reduced markup, then a live WM schedule."""
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/station.html").read_text()


def fixtures():
    def run(page=SAMPLE, station="east-tamaki", error=None, code=0):
        with patch.object(cli, "fetch_text", return_value=page, side_effect=error):
            doc = cli.lookup([station, "--json"])
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["source_url"].startswith(cli.INDEX) and doc["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not doc["results"]
        return doc

    doc = run()
    record, = doc["results"]
    assert doc["meta"]["price_rows"] == 5 and not doc["meta"]["partial"]
    assert record["fees"][0]["prices"] == {"Refuse*": "$12", "Green**": "$11"}
    assert record["fees"][2]["item"] == "Polystyrene / Minimum charge"
    assert record["fees"][3]["item"] == "Polystyrene / Tonnage rate"
    assert record["fees"][3]["prices"]["Extra"] == "$1,010.50"
    assert record["regular_hours"][1]["hours"] == "Closed"
    assert record["notices"][0]["lines"] == ["25 Dec: Closed"]
    assert "No cash" in record["conditions"]
    tonne = '<tr><td>Tonnage rate</td><td>$1,010.50</td></tr>'
    for replacement in ("", tonne.replace("Tonnage rate", "Vehicle weigh"),
                        tonne.replace("<td>$", '<td colspan="2">$')):
        missing = run(SAMPLE.replace(tonne, replacement))
        assert missing["meta"]["partial"] and "Polystyrene" in str(missing["meta"]["skipped"])
        extras = missing["results"][0]["fees"]
        assert extras[-1] == {"section": "extra", "item": "Vehicle weigh", "prices": {"Extra": "$20"}}
        assert not any("Polystyrene / Vehicle weigh" in fee["item"] for fee in extras)
    for change in ("", "TBC", "<del>$12</del>", '<span style="display:none">$12</span>'):
        meta = run(SAMPLE.replace("$12", change, 1))["meta"]
        assert meta["partial"] and meta["price_rows"] == 4 and meta["skipped"] == ["Price: 0 - 30kg"]
    assert run(SAMPLE.replace("8am - 4pm", ""))["meta"]["skipped"] == ["Hours: Monday"]
    damaged = SAMPLE.replace("8am - 4pm", "").replace("<td>Closed</td>", "<td></td>")
    partial = run(damaged)
    assert partial["meta"]["partial"] and partial["meta"]["hours_rows"] == 0
    assert "hours unknown" in partial["meta"]["warning"]
    assert partial["results"][0]["fees"] == record["fees"]
    assert partial["results"][0]["notices"] == record["notices"]
    for bad in ("", SAMPLE[:-9], SAMPLE.replace("Green**", "Glass"), SAMPLE.replace("<table>", "<table hidden>", 1),
                SAMPLE.replace("</html>", '<a rel="next">Next</a></html>'), SAMPLE.replace("GST", ""),
                SAMPLE.replace("East Tamaki", "North Shore")):
        run(bad, code=6)
    run(station="unknown", code=2)
    run(error=cli.nzfetch.Blocked("403"), code=4)
    run(error=cli.nzfetch.FetchError("timeout"), code=5)
    assert run(error=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture WM schedules, prices and exceptions")
    data = cli.lookup(["North Shore"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        row, = data["results"]
        assert row["fees"] and row["site_details"]
        print("[PASS] live WM North Shore", data["meta"]["price_rows"], "price rows", data["meta"]["skipped"])
