#!/usr/bin/env python3
"""Offline reporting dates, completeness, filters and failures."""
from contextlib import redirect_stdout
from datetime import timedelta
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, TOTAL, check_fixture


def invoke(*args, total=TOTAL, rows=SAMPLE, expected=0, now=NOW):
    with patch.object(cli, "SITES", 2), patch.object(cli.time, "sleep"), patch.object(
            cli, "datetime", wraps=cli.datetime) as clock, patch.object(
            cli, "fetch", side_effect=[[total], rows]), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = now
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--site", "mr/10")
    assert data["meta"]["paging_complete"] and data["meta"]["season_rows"] == 3
    assert data["meta"]["latest_data"] == "2026-12-22" and len(data["results"]) == 1
    assert data["results"][0]["micro_result"] == "NS"
    later = NOW + timedelta(days=14)
    assert "ten days old" in invoke(now=later)["meta"]["limitation"]
    assert invoke("--date", "2026-12-22", "--site", "cot", now=later)["results"][0]["micro_result"] == "270"
    for args in (["--site", "unknown"], ["--site", " "], ["--date", "2027-04-28"], ["--date", "today"]):
        invoke(*args, expected=2)
    counts, records = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    blank, = counts
    empty = invoke(total=blank, rows=records)
    invoke(total=dict(blank, max_updated_at=None), rows=[], expected=6)
    invoke(total=dict(blank, error="maintenance"), rows=[], expected=6)
    with patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (json.dumps(counts).encode(), "application/json", cli.TOTALS),
            (b"[]", "application/json", cli.BASE)]):
        assert cli.lookup([])["error"]["code"] == 6
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[
                (json.dumps(counts).encode(), "application/json", cli.TOTALS),
                (json.dumps(records).encode(), "application/json", cli.URL.replace("$", "%24"))]
        ), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No sample results listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    invoke(total=dict(blank, count_micro_result="1"), rows=[], expected=6)
    assert empty["results"] == [] and "listed" in empty["meta"]["limitation"]
    [total], pending = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/scheduled.json").read_text())
    assert cli.parse(total, pending, NOW) == {}
    for bad in (dict(pending[0], **{":updated_at": "2026-12-24T00:00:00Z"}),
                dict(pending[0], **{":updated_at": "bad date"}),
                dict(pending[0], error="unavailable"), dict(pending[0], micro_result=None),
                dict(pending[0], date="2027-04-29T00:00:00.000", row_id="20270429" + pending[0]["site"])):
        try:
            cli.parse(total, [bad, *pending[1:]], NOW)
        except ValueError:
            pass
        else:
            raise AssertionError("Unverified scheduled samples accepted")
    for rows in ([], SAMPLE[:-1], [SAMPLE[0]] * 3, [{}] * 3):
        invoke(rows=rows, expected=6)
    for values in ({"micro_result": None}, {"micro_compliance": "Maybe"}, {"micro_result": "0.5 mg"},
                   {"site": "XX"}, {"row_id": "wrong"}, {":updated_at": "bad"}, {"date": "unknown"}):
        broken = [dict(SAMPLE[0], **values), *SAMPLE[1:]]
        doc = invoke(rows=broken)
        assert [r["site"] for r in doc["results"]] == ["MR/5"]
        m = doc["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "Tharwa Bridge" in m["skipped"][0]
        invoke("--site", "Tharwa", rows=broken, expected=6)
    duplicate = [*SAMPLE, dict(SAMPLE[0], micro_result="8")]
    doc = invoke(rows=duplicate, total=dict(TOTAL, count="4", count_micro_result="3"))
    assert doc["meta"]["skipped_count"] == 2 and len(doc["results"]) == 1
    missing = invoke(rows=SAMPLE[1:], total=dict(TOTAL, count="2", count_micro_result="1"))
    assert missing["meta"]["partial"] and missing["meta"]["incomplete_dates"] == ["2026-12-22"]
    site = dict(SAMPLE[0], name="Uriarra East & West", location_1={"type": "Point", "coordinates": [149, -35]})
    old = dict(site, date="2026-12-21T00:00:00.000", row_id="20261221MR/10", micro_result="<2")
    other = dict(SAMPLE[1], date=old["date"], row_id="20261221MR/5")
    rows = [old, other, site, *SAMPLE[1:]]
    counts = dict(TOTAL, count="5", count_micro_result="4")
    history = invoke("--site", "‘Ūriarra–East and West’", "--history", rows=rows, total=counts)
    assert not history["meta"]["partial"] and history["meta"]["report_date"] is None
    assert [(r["date"], r["micro_result"]) for r in history["results"]] == [
        ("2026-12-22", "NS"), ("2026-12-21", "<2")]
    assert invoke("--site", "‘mr/10’", rows=rows, total=counts)["results"] == history["results"][:1]
    invoke("--history", "--date", "2026-12-22", expected=2)
    with patch.object(cli, "SITES", 2), patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch", side_effect=[[counts], rows]), patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = NOW
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--bbox", "149,-35,150,-34", "--format=geojson"]) == 0
        geo = json.loads(out.getvalue())
        assert geo["type"] == "FeatureCollection" and geo["meta"]["returned"] == 1
        assert geo["features"][0]["geometry"] == site["location_1"]
        assert geo["features"][0]["properties"]["micro_result"] == "NS"
        assert geo["meta"]["skipped_count"] == 1 and "Cotter" in geo["meta"]["skipped"][0]
    invoke("--bbox", "NaN,-36,150,-35", expected=2)
    invoke("--bbox", "149,-35,150,-34", expected=6)
    bad_pin = dict(site, location_1={"type": "Point", "coordinates": [149, -95]})
    damaged = [bad_pin, *SAMPLE[1:]]
    result = invoke("--site", "MR/10", rows=damaged)
    assert result["results"][0]["micro_result"] == "NS"
    assert result["results"][0]["longitude"] is None and result["results"][0]["latitude"] is None
    assert result["meta"]["partial"] and "MR/10" in result["meta"]["coordinate_issues"][0]
    assert not result["meta"]["incomplete_dates"] and not result["meta"]["skipped_count"]
    spatial = invoke("--site", "MR/10", "--format", "geojson", rows=damaged, expected=6)
    assert spatial["meta"]["skipped_count"] == 1
    island = dict(SAMPLE[1], name="Pine Island")
    beaches = [site, island, dict(SAMPLE[-1], name="Pine Island")]
    assert [r["site"] for r in invoke("--site", "&", rows=beaches)["results"]] == ["MR/10"]
    revised = dict(SAMPLE[0], **{":updated_at": "2026-12-23T09:00:00Z"})
    invoke(rows=[revised, *SAMPLE[1:]], expected=6)
    with patch.object(cli, "SITES", 2), patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch", side_effect=[[counts], [old, other, site, None, SAMPLE[-1]]]), patch.object(
            cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        assert cli.main(["--site", "Uriarra", "--history"]) == 0
    assert "Partial season. Skipped 1 row 4" in out.getvalue()
    assert "2026-12-22 MR/10" in out.getvalue() and "2026-12-21 MR/10" in out.getvalue()
    assert "Longitude 149 latitude -35" in out.getvalue()
    invoke("--date", "2026-10-19", rows=broken, expected=6)
    invoke(total=dict(TOTAL, count="3000"), expected=6)
    invoke(total=dict(TOTAL, count_micro_result="1"), expected=6)
    invoke(now=NOW - timedelta(days=5), expected=6)
    invoke(rows=cli.nzfetch.Blocked("403"), expected=4)
    invoke(rows=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(rows=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
