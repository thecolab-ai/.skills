#!/usr/bin/env python3
"""Offline council fee schedule and failure tests."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, PAGE, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, code=0, final=cli.URL):
    response = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]):
        data = cli.lookup([*args, "--json"], NOW)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    query(final=cli.URL + "/maintenance", code=6)
    bokashi = PAGE.replace("Optional garden waste bin", "Bokashi - 10lt bin")
    assert query("--search", "10 lt", page=bokashi)["meta"]["returned"] == 1
    assert query("--search", "50 kg")["results"] == query("--search", "50kg")["results"]
    oil, = query("--search", "Green Island oil")["results"]
    assert oil["item"] == "Oil (per litre)" and oil["price"] == "$2.00"
    assert query("--search", "“Waikōuāiti” minimum")["meta"]["returned"] == 1
    assert query("--search", "ewaste")["results"] == query("--search", "e–waste")["results"]
    both = PAGE.replace("Clay cover", "Clean fill").replace("Clay minimum", "Cleanfill minimum")
    assert query("--search", "clean fill", page=both)["meta"]["returned"] == 2
    assert query("--search", "cleanfill", page=both)["meta"]["returned"] == 2
    assert query("--search", "clean f", page=both)["results"][0]["item"] == "Clean fill per tonne"
    data = query("--search", "WAIKOUAITI")
    assert data["meta"]["returned"] == 2 and data["meta"]["paging_complete"]
    assert [r["price"] for r in data["results"]] == ["$132.00", "$132.00"]
    assert "minimum" in data["results"][0]["item"] and "cubic metre" in data["results"][1]["item"]
    assert query("--search", "e-waste")["results"][0]["price"] == "As per recovery costs"
    fines = '<table title="Littering Offences 2021/22 Fees and Charges"><tr><td>$400.00</td></tr></table>'
    assert query(page=PAGE.replace("</article>", fines + "</article>"))["results"] == query()["results"]
    for args in [("--search", " "), ("--search", "Dolphins"), ("--page", "2")]:
        query(*args, code=2)
    assert "Stale" in query(page=PAGE.replace("2026/27", "2025/26"))["meta"]["note"]
    for page in ("", PAGE[:-12], PAGE.replace("<table ", "<table hidden ", 1),
                 PAGE.replace("GST Inclusive", "<del>GST Inclusive</del>"), PAGE.replace("2026/27", "2025/27"), PAGE.replace("GST Inclusive", "GST Extra"),
                 PAGE.replace("2026/27 (GST", "2027/28 (GST", 1), PAGE.replace("25 Jun 2026", "25 Jun 2027"),
                 PAGE.replace("Landfill charges", "Other"), PAGE.replace("</table>", ""), PAGE + '<a rel="next">'):
        query(page=page, code=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL)):
        assert cli.lookup([], NOW.replace(year=2027, month=6))["meta"]["fee_period"] == "2026/27"
        assert "Stale" in cli.lookup([], NOW.replace(year=2027, month=7))["meta"]["note"]
    for page in (PAGE.replace("$17.00", "<span hidden>$17.00</span>"),
                 PAGE.replace("$17.00", ""), PAGE.replace("$17.00", "<del>$17.00</del>"),
                 PAGE.replace('table11039r1c1"> General Solid', 'table11039r1c2"> General Solid')):
        data = query(page=page)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["returned"] == 13 and "General Solid Waste" in data["meta"]["skipped"][0]
        query("--search", "General Solid Waste per 50kg", page=page, code=6)
    notice, = [line for line in PAGE.splitlines() if "As per recovery costs" in line]
    for replacement in ("", notice.replace("As per recovery costs", ""), notice.replace("As per recovery costs", "TBC")):
        data = query(page=PAGE.replace(notice, replacement))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["returned"] == 13 and "e-Waste" in data["meta"]["skipped"][0]
        assert data["results"][-2]["price"] == "$95.00"
    label = "Green Island Transfer Station &ndash; Vegetation for composting only (excludes ETS)"
    struck = label.replace("(excludes ETS)", "<del>(excludes ETS)</del>")
    for empty in ("<strong></strong>", "&nbsp;", f"<strong>{struck}</strong>"):
        data = query(page=PAGE.replace(f"<strong>{label}</strong>", empty))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "100% vegetation" in data["meta"]["skipped"][0]
        assert data["results"][1]["item"] == "Clay cover per tonne"
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    import nztime
    assert cli.nztime.NZ.utcoffset(cli.datetime(2027, 1, 1)).total_seconds() == 13 * 3600
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
