#!/usr/bin/env python3
"""Deterministic checks of the indicator tables, periods, missing figures and failures."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

PAGE = saved("body.html")  # all 14 real tables, without styling
SITE = {cli.URL: PAGE}


def swap(old: bytes, new: bytes) -> dict:
    assert old in PAGE, old
    return {cli.URL: PAGE.replace(old, new, 1)}


def test_premature_is_not_a_weight():
    ask(SITE, "rates", "--indicator", "premature", code=2)


def test_missing_denominator():
    odd = swap(b"<td>207.4</td><td>957</td><td>461490</td>", b"<td>.</td><td>957</td><td>.</td>")
    assert "denominator unavailable" in ask(odd, "rates", "--indicator", "PQI08", text=True)


def test_selected_period():
    other = {cli.URL: PAGE.replace(b"_2025Q4", b"_2026Q1", 3)}
    assert ask(other, "rates", "--indicator", "PQI08")["meta"]["latest_data"] == "2025-12-31"


def check_fixtures():
    test_premature_is_not_a_weight()
    test_missing_denominator()
    test_selected_period()
    assert len(ask(SITE, "indicators")["results"]) == 14
    data = ask(SITE, "rates", "--indicator", "heart failure")
    rows = {x["district"]: x for x in data["results"]}
    assert len(rows) == 20 and data["meta"]["latest_data"] == "2025-12-31" and data["meta"]["indicators_matched"] == ["PQI08 Heart Failure"]
    one = rows["Auckland"]
    assert (one["rate"], one["per"], one["count"], one["out_of"], one["period_start"], one["period_end"], one["population"]) == (
        207.4, 100000, 957, 461490, "2025-01-01", "2025-12-31", "population aged 15 years and over")
    assert {x["indicator"] for x in ask(SITE, "rates", "--indicator", "diabetes", "--district", "tairawhiti")["results"]} == {"PQI01", "PQI03", "PQI14", "PQI16"}
    assert {x["indicator"] for x in ask(SITE, "rates", "--indicator", "asthma")["results"]} == {"PQI05", "PQI15"}
    assert len(ask(SITE, "rates", "--district", "Counties Manukau")["results"]) == 14
    trend = ask(SITE, "trend", "--indicator", "pqi 8", "--district", "canterbury")["results"]
    assert len(trend) == 8 and trend[0]["period_start"] == "2023-04-01" and trend[0]["period_end"] == "2024-03-31"
    assert "count" not in trend[0] and trend[-1]["count"] == 1215 and trend[-1]["rate"] == 251.5
    # Each unit is read from the page: per 1,000 newborns, per 1,000 appendicitis admissions, ages 15 to 39.
    assert [(x["per"], x["population"]) for c in ("9", "2", "15") for x in ask(SITE, "rates", "--indicator", c, "--district", "Lakes")["results"]] == [
        (1000, "newborns"), (1000, "admissions for listed appendicitis, among people aged 15 years and older"), (100000, "population aged from 15 to 39 years")]
    # A dot is a missing figure. It is not zero and not a fault.
    dot = ask(SITE, "rates", "--indicator", "amputation", "--district", "Southern")
    assert dot["results"][0]["rate"] is None and dot["results"][0]["count"] is None and not dot["meta"]["partial"]
    assert "no figure (dot in the source)" in ask(SITE, "rates", "--indicator", "PQI16", text=True)
    assert "far too low" in ask(SITE, "rates", "--indicator", "low birth weight")["meta"]["note"]
    for words in (("rates",), ("rates", "--indicator", "stroke"), ("rates", "--indicator", "hospital admissions"), ("rates", "--indicator", "PQI04"),
                  ("rates", "--district", "Otago"), ("trend", "--district", "Lakes"), ("trend",), ()):
        ask(SITE, *words, code=2)

    # One odd cell, row or table costs only itself.
    odd = swap(b"<td>207.4</td>", b"<td>n/a</td>")
    data = ask(odd, "rates", "--indicator", "PQI08")
    assert len(data["results"]) == 19 and "Auckland" in data["meta"]["skipped_records"][0]
    assert not ask(odd, "rates", "--indicator", "PQI08", "--district", "Lakes")["meta"]["partial"]
    ask(odd, "rates", "--indicator", "PQI08", "--district", "Auckland", code=6)
    data = ask(swap(b"<td>207.4</td>", b"<td>270.4</td>"), "rates", "--indicator", "PQI08")  # no longer agrees with its own count
    assert "does not match" in data["meta"]["skipped_records"][0]
    data = ask({cli.URL: PAGE.replace(b"<td>Lakes</td>", b"<td>Te Manawa Taki</td>")}, "rates", "--indicator", "PQI08")
    assert len(data["results"]) == 19 and data["meta"]["skipped"] == 1
    data = ask(swap(b"PQI08 - Heart Failure", b"Heart Failure"), "rates", "--district", "Lakes")
    assert len(data["results"]) == 13 and "PQI08" in data["meta"]["skipped_records"][0]
    ask(swap(b"PQI08 - Heart Failure", b"Heart Failure"), "rates", "--indicator", "heart failure", code=6)
    ask({cli.URL: PAGE.replace(b"_2025Q4_N", b"_N")}, "rates", "--indicator", "PQI08", code=6)
    assert cli.quarter_end("2026Q1").isoformat() == "2026-03-31" and cli.quarter_end("2026Q2").isoformat() == "2026-06-30"
    assert "STALE" in ask(SITE, "indicators", now=cli.r.datetime(2027, 8, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.URL, "rates", "--indicator", "PQI08")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("indicators, periods, units, missing figures, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
