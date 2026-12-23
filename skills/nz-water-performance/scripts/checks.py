#!/usr/bin/env python3
"""Offline checks: the real CLI run against small trimmed source files."""
from __future__ import annotations

import io
import json
import pathlib
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import cli
import support

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def call(route, *argv: str) -> tuple[int, dict]:
    """Run a command with route(url) -> bytes in place of the network."""
    out = io.StringIO()
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert (code == 0) == ("error" not in data) and (code == 0 or data["results"] == []), data
    # The plain-text form must work, or fail, the same way.
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), \
            redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        assert cli.main(list(argv)) == code
    return code, data


def raises(error):
    def route(_url):
        raise error
    return route


def check_source_failures(*argv: str) -> None:
    """Blocked, missing, timed-out and web-page answers are errors, never an empty result."""
    fetch = support.nzfetch
    assert call(raises(fetch.Blocked("HTTP 403")), *argv)[0] == 4
    code, data = call(raises(fetch.RateLimited("HTTP 429", retry_after="60")), *argv)
    assert code == 4 and data["error"]["retry_after"] == "60"
    assert call(raises(fetch.FetchError("HTTP 404 from x")), *argv)[0] == 5
    assert call(raises(fetch.FetchError("network error: timed out")), *argv)[0] == 5
    assert call(lambda _: b"<html>maintenance</html>", *argv)[0] == 6
    assert call(lambda _: b"", *argv)[0] == 6


LIVE_PROBES = [(["supply", "QUE001"], 1), (["rank", "--metric", "leakage"], 10), (["wastewater", "--status", "expired"], 1)]


def zipped(folder: str, names, edit=None) -> bytes:
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        for name in names:
            text = (FIXTURES / name).read_text(encoding="utf-8")
            book.writestr(f"{folder}/Release {name}", edit(name, text) if edit else text)
    return buffer.getvalue()


def source(edit=None, count: int | None = None):
    def dataset(name: str, file: str) -> dict:
        url = f"https://catalogue.data.govt.nz/dataset/x/{file}"
        return {"name": name, "license_title": "CC", "resources": [{"name": "CSV files", "url": url, "last_modified": "2026-09-20T00:00:00"}]}

    def route(url: str) -> bytes:
        if "package_search" in url:
            sets = [dataset("drinking-water-regulation-report-2024", "old-csv.zip"), dataset("drinking-water-regulation-report-2025", "safety-csv.zip"),
                    dataset("national-environmental-performance-report-23-24", "old-csv.zip"),
                    dataset("network-environmental-performance-report-24-25", "network-csv.zip"),
                    dataset("national-environment-performance-report-provisional-data-release-24-25", "old-csv.zip")]
            return json.dumps({"success": True, "result": {"count": count or len(sets), "results": sets}}).encode()
        assert "old" not in url, "must read the newest final report"
        if "safety" in url:
            return zipped("a", ("supply release data.csv", "DWQAR release data.csv"), edit)
        return zipped("b", ("DW_Network.csv", "WW_Consent.csv", "WW_Network.csv"), edit)
    return route


def run() -> None:
    live = source()
    code, data = call(live, "supply", "queenstown")
    row = data["results"][0]
    assert code == 0 and (row["unsafe_water_notices"], row["network"]["leakage_index"], row["network"]["household_use_litres_per_day"]) == (3, 6.4, 750), row
    assert row["rule_results"]["distribution_safety_assurance"] == "Partially met"
    assert "calendar year 2025" in data["meta"]["latest_data"] and "not show whether the water is safe today" in data["meta"]["note"]
    code, data = call(live, "supply", "HOO001")
    net = data["results"][0]["network"]
    assert data["results"][0]["advisory_days"] == 113 and net["water_lost_m3"] is None and net["not_available_reason"] == "Data Not Available"
    assert call(live, "supply", "Atlantis")[0] == 2 and call(live, "supply", "Queenstown", "--region", "Narnia")[0] == 2
    print("[PASS] one supply joins safety notices, rule results and leakage, and keeps gaps as null")

    code, data = call(live, "council", "Watercare")
    assert [(r["supply_id"], r["lab_bacteria_exceedances"], r["leakage_index"]) for r in data["results"]] == [("AUC003", 3, 2.3)], data
    code, data = call(live, "council", "Queenstown Lakes", "--limit", "1")
    assert (data["meta"]["total"], data["meta"]["returned"], data["meta"]["complete"]) == (2, 1, False)
    code, data = call(live, "council", "Greater Wellington")
    assert "not in the drinking water report" in data["results"][0]["safety_data"]
    assert call(live, "council", "council")[0] == 2 and call(live, "council", "Gotham")[0] == 2
    print("[PASS] council answers join on supply ID across differently named providers")

    code, data = call(live, "rank", "--metric", "leakage")
    assert [r["value"] for r in data["results"]] == [100, 62, 6.4, 2.3] and data["results"][0]["confidence"] == "1 - Very Uncertain"
    assert data["meta"]["not_reported"] == 2, "unreported networks are counted, not ranked as zero"
    code, data = call(live, "rank", "--metric", "water-loss", "--by", "council")
    assert (data["results"][1]["council"], data["results"][1]["value"]) == ("Queenstown Lakes District Council", 2506326), data
    assert call(live, "rank", "--metric", "leakage", "--by", "council")[0] == 2
    # Regression: a council that left out a network was ranked lowest on the part it did report.
    small = lambda n, t: t + "Queenstown Lakes District Council,NEW001,New,1,,,Data Not Available,,4 - Reliable,1,,4 - Reliable\n" if n.startswith("DW") else t
    data = call(source(small), "rank", "--metric", "water-loss", "--by", "council", "--lowest")[1]
    last = data["results"][-1]
    assert (last["council"], last["value"], last["partial_value"], last["networks_not_reported"]) == ("Queenstown Lakes District Council", None, 2506326, 1), data
    assert all(r["value"] is not None for r in data["results"][:-1]) and "Queenstown Lakes" in data["meta"]["not_ranked"] and not data["meta"]["complete"], data["meta"]
    assert call(live, "rank", "--metric", "advisory-days")[1]["results"][0]["value"] == 113
    print("[PASS] rankings count what was not reported and refuse totals that make no sense")

    # Regression: of two networks sharing an ID only the last was shown, and one listed twice was counted twice.
    def more(line: str):
        return source(lambda n, t: t + line if n.startswith("DW_") else t)

    shared = more("Queenstown Lakes District Council,QUE001,Frankton Zone,310181,,137788,,8.47,4 - Reliable,0,,4 - Reliable\n")
    data = call(shared, "council", "Queenstown Lakes")[1]
    assert [(r["supply"], r["water_lost_m3"], "unsafe_water_notices" in r) for r in data["results"]] == [
        ("Queenstown", 2383018, True), ("Frankton Zone", 137788, False), ("Lake Hayes", 123308, True)], data
    assert data["meta"]["total"] == 3 and "same supply ID as Queenstown" in data["results"][1]["safety_data"], data
    row = call(shared, "supply", "QUE001")[1]["results"][0]
    assert row["network"]["water_lost_m3"] == 2383018 and [n["supply"] for n in row["other_networks_with_this_id"]] == ["Frankton Zone"], row
    renamed = source(lambda n, t: (t + "Queenstown Lakes District Council,QUE001,Frankton Zone,1,,2,,3,4 - Reliable,0,,4 - Reliable\n").replace(",Queenstown,", ",Queenstown Hill,")
                     if n.startswith("DW_") else t)
    row = call(renamed, "supply", "QUE001")[1]["results"][0]
    assert row["network"] is None and len(row["other_networks_with_this_id"]) == 2, row
    twice = more("Southland District Council,TEA002,Te Anau,1134954,,238162,,62,5 - Highly Reliable,764,,5 - Highly Reliable\n")
    data = call(twice, "rank", "--metric", "water-loss")[1]
    assert [r["supply_id"] for r in data["results"]].count("TEA002") == 1, data
    data = call(twice, "rank", "--metric", "water-loss", "--by", "council")[1]
    assert [(r["value"], r["networks_reported"]) for r in data["results"] if r["council"].startswith("Southland")] == [(238162, 1)], data
    clash = more("Southland District Council,TEA002,Te Anau,1134954,,999,,62,5 - Highly Reliable,764,,5 - Highly Reliable\n")
    net = call(clash, "supply", "TEA002")[1]["results"][0]["network"]
    assert net["water_lost_m3"] is None and net["leakage_index"] == 62 and "different water_lost_m3" in net["not_available_reason"], net
    data = call(clash, "rank", "--metric", "water-loss")[1]
    assert "TEA002" not in [r["supply_id"] for r in data["results"]] and data["meta"]["complete"] is False, data
    # Regression: the council answer dropped the reason, and called itself complete.
    data = call(clash, "council", "Southland")[1]
    row = data["results"][0]
    assert row["water_lost_m3"] is None and "different water_lost_m3" in row["not_available_reason"], row
    assert data["meta"]["complete"] is False and "Te Anau (TEA002" in data["meta"]["warnings"][0], data["meta"]
    # Regression: a network of another council under the same ID was shown as this council's, with its safety figures.
    border = more("Southland District Council,QUE001,Frankton Zone,310181,,137788,,8.47,4 - Reliable,0,,4 - Reliable\n")
    assert [r["supply"] for r in call(border, "council", "Queenstown Lakes")[1]["results"]] == ["Queenstown", "Lake Hayes"]
    rows = call(border, "council", "Southland")[1]["results"]
    assert [(r["supply"], r["water_lost_m3"], "unsafe_water_notices" in r) for r in rows] == [("Te Anau", 238162, True), ("Frankton Zone", 137788, False)], rows
    assert "is Queenstown, run by Queenstown Lakes" in rows[1]["safety_data"], rows
    assert call(border, "supply", "QUE001")[1]["results"][0]["other_networks_with_this_id"][0]["council"] == "Southland District Council"
    # Regression: a sole network under the ID was taken as the supply's own, whoever ran it.
    foreign = source(lambda n, t: t.replace("Queenstown Lakes District Council,QUE001,Queenstown,", "Southland District Council,QUE001,Frankton Zone,") if n.startswith("DW_") else t)
    rows = call(foreign, "council", "Southland")[1]["results"]
    assert [(r["supply"], "unsafe_water_notices" in r) for r in rows] == [("Te Anau", True), ("Frankton Zone", False)], rows
    row = call(foreign, "council", "Queenstown Lakes")[1]["results"][0]
    assert (row["supply"], row["unsafe_water_notices"], row["water_lost_m3"]) == ("Queenstown", 3, None) and "Frankton Zone, run by Southland" in row["not_available_reason"], row
    row = call(foreign, "supply", "QUE001")[1]["results"][0]
    assert row["network"] is None and "could not be shown" in row["network_note"] and len(row["other_networks_with_this_id"]) == 1, row
    # The name or the supplier is enough: names are respelt, and some networks changed hands between the reports.
    for old, new in ((",QUE001,Queenstown,", ",QUE001,Queenstown Town,"), ("Queenstown Lakes District Council,QUE001", "Lakes Water,QUE001")):
        joined = source(lambda n, t, old=old, new=new: t.replace(old, new) if n.startswith("DW_") else t)
        assert call(joined, "supply", "QUE001")[1]["results"][0]["network"]["water_lost_m3"] == 2383018, new
    # Regression: a ranking showed no confidence rating, and no reason, when the repeated rows gave two.
    rated = more("Southland District Council,TEA002,Te Anau,1134954,,238162,,62,4 - Reliable,764,,5 - Highly Reliable\n")
    data = call(rated, "rank", "--metric", "leakage")[1]
    row = next(r for r in data["results"] if r["supply_id"] == "TEA002")
    assert (row["value"], row["confidence"]) == (62, None) and "Te Anau (TEA002" in data["meta"]["warnings"][0] and data["meta"]["complete"] is False, data
    assert "warnings" not in call(rated, "rank", "--metric", "consumption")[1]["meta"]
    assert "warnings" not in call(rated, "rank", "--metric", "water-loss", "--by", "council")[1]["meta"]
    print("[PASS] networks sharing an ID are all shown, and one listed twice counts once")

    # Regression: a consent with no network ID was given the name of some plant that has none either.
    nameless = source(lambda n, t: t + "Waipa District Council,,Tutukaka\n" if n.startswith("WW_Network") else t.replace("WWN-00359", "") if n.startswith("WW_Consent") else t)
    assert [r["plant"] for r in call(nameless, "wastewater", "--council", "Waipa")[1]["results"]] == ["Te Awamutu", None]
    code, data = call(live, "wastewater", "--council", "Carterton", "--status", "expired")
    assert [(r["plant"], r["expiry_date"], r["in_use"]) for r in data["results"]] == [("Carterton", "2023-01-17", "No")]
    assert call(live, "wastewater", "--council", "Waipa")[1]["results"][1]["plant"] is None, "an unmatched plant stays unnamed"
    assert call(source(lambda n, t: t.replace("2023-01-17 00:00:00", "Unlimited")), "wastewater", "--council", "Carterton")[1]["results"][-1]["expiry_text"] == "Unlimited"
    # Regression: Whanganui consents were given Whangarei's Ngunguru plant, because both councils use WWN-00418.
    theirs = source(lambda n, t: t + "Whangarei District Council,WWN-00359,Ngunguru\n" if n.startswith("WW_Network") else t)
    row = call(theirs, "wastewater", "--council", "Waipa")[1]["results"][1]
    assert row["network_id"] == "WWN-00359" and row["plant"] is None and "Ngunguru, run by Whangarei" in row["plant_note"], row
    both = source(lambda n, t: t + "Whangarei District Council,WWN-00360,Ngunguru\n" if n.startswith("WW_Network") else t.replace("WWN-00360", "wwn-00360") if n.startswith("WW_Consent") else t)
    row = call(both, "wastewater", "--council", "Waipa")[1]["results"][0]
    assert row["plant"] == "Te Awamutu" and "plant_note" not in row, row
    print("[PASS] wastewater consents keep the reported status, date and text")

    def private(name: str, text: str) -> str:
        return text.replace("Queenstown,Networked supply,Queenstown Lakes District Council,Council", "J & M Example Water Supply,Networked supply,J Example,Private and Community") if name.startswith("supply") else text

    code, data = call(source(private), "supply", "QUE001")
    row = data["results"][0]
    assert code == 0 and (row["supply"], row["supplier"]) == ("J & M Example Water Supply", "J Example"), "names as published"
    ranked = call(source(private), "rank", "--metric", "unsafe-notices")[1]
    assert "J Example" not in json.dumps(ranked.get("results", [])), "rankings stay with council and government networks"
    print("[PASS] private suppliers are named as published and left out of rankings")

    assert call(source(count=500), "supply", "QUE001")[0] == 6, "a cut-off catalogue answer"
    assert call(source(lambda n, t: t.replace("Infrastructure leakage index", "Leak index")), "rank", "--metric", "leakage")[0] == 6
    assert call(source(lambda n, t: t.replace("6.4", "six")), "rank", "--metric", "leakage")[0] == 6
    assert call(source(lambda n, t: t.replace("active in 2025", "active in 2024")), "supply", "QUE001")[0] == 6
    assert call(source(lambda n, t: t.replace("Expired", "Lapsed").replace("Active", "Live")), "wastewater")[0] == 6
    check_source_failures("rank", "--metric", "leakage")
    print("[PASS] changed columns, values and catalogue answers are errors")


if __name__ == "__main__":
    run()
