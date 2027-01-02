#!/usr/bin/env python3
"""Exercise the gas cylinder records offline, from trimmed copies of WorkSafe's own workbooks."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path

import cli
from contract_test import audit_skill
from testkit import FIXTURES, check_failures, fixture, run
from workbook import Workbook

LIVE = ["cylinder", "LAB 143a"]


def pages() -> dict:
    read = {name: (FIXTURES / f"{name}.xlsx").read_bytes() for name in
            ("cylinders", "special", "fittings", "agencies", "standards-approved", "standards-withdrawn", "standards-fittings")}
    return {cli.PAGE: fixture("records-page.html"), "20839-record-of-gas-cylinders/latest/": read["cylinders"],
            "20837-public-record-of-special-gas-cylinders/latest/": read["special"],
            "20785-approved-lpg-cylinder-fittings/latest/": read["fittings"],
            "20786-recognised-and-withdrawn-cylinder-inspection-agencies/latest/": read["agencies"],
            "20782-approved-cylinder-design-standards/latest/": read["standards-approved"],
            "20783-withdrawn-cylinder-design-standards/latest/": read["standards-withdrawn"],
            "20784-approved-cylinder-fitting-standards/latest/": read["standards-fittings"]}


def edited(blob: bytes, old: str, new: str, part: str = "xl/sharedStrings.xml") -> bytes:
    """The same workbook with one piece of text changed."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as source, zipfile.ZipFile(out, "w") as target:
        for name in source.namelist():
            body = source.read(name).decode()
            if name == part:
                assert old in body, old
                body = body.replace(old, new)
            target.writestr(name, body)
    return out.getvalue()


def check_cylinders(site: dict) -> None:
    held = run(["cylinder", "lab143A"], site)
    row = held["results"][0]
    assert row["number"] == "LAB 143a" and row["marking"] == "WITHDRAWN 31/10/2017"
    assert row["comments"] == "Must not be tested or filled" and row["expiry_date"] == "Not applicable"
    key = next(k for k in site if k.startswith("20839-"))
    changed = edited(site[key], "LAB 143a - WITHDRAWN 31/10/2017", "LAB 625  -Partially withdrawn")
    partial = run(["cylinder", "LAB625"], {**site, key: changed})["results"][0]
    assert partial["number"] == "LAB 625" and partial["marking"] == "Partially withdrawn"
    meta = held["meta"]
    assert meta["latest_data"] == "2025-03" and meta["files"]["standard"]["register_date"] == "2026-11-04"
    assert "Hydrogen" in meta["register_notes"][0] and "UN cylinders" in meta["note"] and not meta["partial"]
    none = run(["cylinder", "139"], site)["meta"]
    assert none["matched"] == 0 and "does not show" in none["no_match_note"]
    assert none["other_approvals_with_the_same_digits"] == [f"LAB 139{c} (standard)" for c in "abcde"]
    several = run(["cylinder", "LAB7667SP", "--limit", "2"], site)
    assert several["meta"]["matched"] == 4 and several["meta"]["truncated"] and "serial number" in several["meta"]["several_note"]
    assert all("condemned" in r["comments"] for r in several["results"])
    named = run(["cylinder", "LAB2339"], site)
    assert named["results"][0]["number"] == "LAB 2339"
    assert [r["number"] for r in named["meta"]["entries_that_mention_this_number"]] == ["LAB7725SP"]
    # LABDEC1801 and LAB 1801 are different approvals.
    close = run(["cylinder", "LAB7663SP"], site)
    assert not close["results"] and close["meta"]["other_approvals_with_the_same_digits"] == ["LAS7663SP (special)"]
    assert run(["cylinder", "LAS7663SP"], site)["meta"]["matched"] == 4
    assert run(["cylinder", "LAB1801"], site)["results"][0]["number"] == "LAB 1801"
    assert run(["cylinder", "LABDEC1801"], site)["results"] == []
    assert run(["cylinder", "LABDEC12008"], site)["results"][0]["manufacturer"] == "Faber"
    # Cells that Excel or WorkSafe filled with something that is not a date or a serial number.
    assert "8242-02-01" in run(["cylinder", "LAB5987SP"], site)["results"][0]["data_notes"][0]
    odd = run(["cylinder", "LAB5806SP"], site)["results"][0]
    assert odd["registration_date"] is None and "1900-01-23" in odd["data_notes"][0]
    placeholder = run(["cylinder", "LAB1002SP"], site)["results"][0]
    assert placeholder["manufacture_date"] is None and "not a real date" in placeholder["data_notes"][0]
    assert run(["cylinder", "LAB2601"], site)["results"][0]["registration_date"] == "2016-02-11"

    assert run(["cylinders", "AA345611"], site)["results"][0]["number"] == "LAB7667SP"
    only = run(["cylinders", "manchester", "tank", "--register", "special", "--limit", "0"], site)
    assert set(only["meta"]["files"]) == {"special"} and {r["register"] for r in only["results"]} == {"special"}
    assert run(["cylinders", "to", "LABDEC1801"], site)["results"][0]["number"] is None
    assert "No record holds" in run(["cylinders", "zzz"], site)["meta"]["no_match_note"]
    text = run(["cylinder", "LAB143a"], site, json_output=False)
    assert "marking: WITHDRAWN 31/10/2017" in text and "[source url]" in text


def check_other_registers(site: dict) -> None:
    fittings = run(["fittings", "--limit", "0"], site)
    assert [r["register_number"] for r in fittings["results"]][:2] == ["CYF2604", "CYF2602"] and fittings["meta"]["matched"] == 7
    assert fittings["meta"]["latest_data"] == "2026-09-02" and "certifier" not in json.dumps(fittings["results"]).lower()
    assert run(["fittings", "348/93"], site)["results"][0]["model"] is None
    assert run(["fittings", "5/76"], site)["results"][0]["registration_date"] == "1976-09-27"
    assert run(["fittings", "cavagna", "b-p110"], site)["results"][0]["register_number"] == "CYF2601"

    active = run(["agencies", "bureau", "--state", "active"], site)
    assert active["meta"]["latest_data"] == "2026-07" and "30 September 2008" in active["meta"]["register_notes"][0]
    assert {r["state"] for r in active["results"]} == {"active"}
    twice = run(["agencies", "british", "inspecting"], site)["results"]
    assert len(twice) == 2 and twice[0]["agency"] == twice[1]["agency"] and twice[0]["scope"] != twice[1]["scope"]
    gone = run(["agencies", "vincotte"], site)["results"][0]
    assert gone["state"] == "inactive" and gone["registration_expired"] == "2016-07-30" and gone["registered"] == "2011-08-19"

    both = run(["standards", "--limit", "0"], site)
    assert both["meta"]["matched"] == 11 and set(both["meta"]["register_notes"]) == {"approved", "withdrawn"}
    assert both["meta"]["latest_data"] == "2024-02-29"
    held = run(["standards", "AS1777"], site)["results"]
    assert [(r["list"], r["group"]) for r in held] == [("approved", "Australian")] and "Must not be filled" in held[0]["notes"]
    assert run(["standards", "DOT-E 6498", "--list", "withdrawn"], site)["meta"]["matched"] == 1  # one entry over two rows
    assert run(["standards", "AS 2473.1-2006"], site)["results"][0]["group"] == "Cylinder valves"
    empty = run(["standards", "AS 9999"], site)
    assert empty["results"] == [] and "No listed standard" in empty["meta"]["no_match_note"]


def check_damage(site: dict) -> None:
    key = "20785-approved-lpg-cylinder-fittings/latest/"
    lost = run(["fittings"], {**site, key: edited(site[key], ">348/93<", "><")})["meta"]
    assert lost["matched"] == 6 and lost["partial"] and "row 33" in lost["skipped"][0]
    run(["fittings"], {**site, key: edited(site[key], "Name of Manufacturer", "Maker")}, 6)
    run(["fittings"], {**site, key: b"<html>not a workbook</html>"}, 6)
    run(["fittings"], {**site, key: site[key][:2000]}, 6)
    run(["fittings"], {**site, key: edited(site[key], "<sst", "<!DOCTYPE x><sst")}, 6)
    run(["fittings"], {**site, key: cli.ws.nzfetch.Blocked("challenge")}, 4)
    run(["fittings"], {**site, cli.PAGE: site[cli.PAGE].replace("20785-approved-lpg", "20785-old")}, 6)
    moved = {**site, cli.PAGE: site[cli.PAGE].replace("20785-", "31000-"), "31000" + key[5:]: site[key]}
    assert "31000-" in run(["fittings"], moved)["meta"]["files"]["fittings"]["url"]
    main = "20839-record-of-gas-cylinders/latest/"
    run(["cylinders", "faber"], {**site, main: edited(site[main], "as of 4 November 2026", "")}, 6)
    run(["cylinders", "faber"], {**site, main: edited(site[main], "LAB 139", "Item ")}, 6)
    for bad in (["cylinder", "abc"], ["cylinder", "LAB"], ["cylinder"], ["cylinders", "-"], ["cylinders", "x", "--register", "un"],
                ["agencies", "--state", "old"], ["standards", "--list", "new"], ["fittings", "--limit", "-1"]):
        run(bad, site, 2)
    rows = Workbook(site[main]).read("Sheet1").rows
    assert max(max(row) for row in rows.values()) <= 26 and any(isinstance(v, date) for v in rows[1869].values())


def check_fixtures() -> None:
    site = pages()
    check_cylinders(site)
    check_other_registers(site)
    check_damage(site)
    check_failures(["cylinder", "LAB1234"])


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    report["checks"].append("source_fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
