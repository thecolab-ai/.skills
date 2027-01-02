#!/usr/bin/env python3
"""Offline checks on eleven real checklist records, then two bounded live reads."""
from __future__ import annotations

import contextlib
from datetime import date
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

import cli

FILES = {p.name: p.read_text(encoding="utf-8") for p in (Path(__file__).resolve().parents[1] / "tests/fixtures/archive").iterdir()}


def pack(**changes: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in FILES.items():
            archive.writestr(name, changes.get(name.split(".")[0], text))
    return out.getvalue()


def gbif(*found: tuple[str, str], end: bool = True) -> dict:
    return {"endOfRecords": end, "results": [{"canonicalName": n, "vernacularNames": [{"vernacularName": v}]} for n, v in found]}


def run(*args: str, raw: bytes | None = None, error: Exception | None = None, names=None, today: date = date(2026, 12, 30)) -> tuple[int, dict]:
    out = io.StringIO()
    lookup = names if isinstance(names, (list, Exception)) else [names or gbif()] * cli.NAME_PAGES
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(pack() if raw is None else raw, "", ""), side_effect=error), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=lookup), \
            patch.object(cli.nztime, "now") as now, contextlib.redirect_stdout(out):
        now.return_value.date.return_value = today
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.PAGE and data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    assert (code == 0) == ("error" not in data) and (code == 0 or data["results"] == [])
    return code, data


def fixtures() -> None:
    code, data = run("list")
    rows = {r["id"]: r for r in data["results"]}
    meta = data["meta"]
    assert code == 0 and len(rows) == 11 == meta["matched"] == meta["total_on_checklist"] and not meta["partial"]
    assert (meta["checklist_version"], meta["latest_data"], meta["licence"]) == ("1.13", "2026-08-26", "CC BY 4.0")
    gorse = rows["165789"]
    assert (gorse["scientific_name"], gorse["invasive_label"], gorse["habitats"]) == ("Ulex europaeus", "invasive", ["terrestrial"])
    assert gorse["pathway"] is None and rows["165569"]["name_status"] is None
    # A blank or "null" label stays unknown. It never becomes "not invasive".
    assert rows["165373"]["invasive_label"] is None and rows["165373"]["establishment"] == "native|introduced"
    assert "&amp;" not in rows["165373"]["references"] and rows["165576"]["name_status"] == "DOUBTFUL"

    # Search: scientific names, then GBIF common names, and a species with a different Latin ending.
    assert [r["id"] for r in run("search", "ulex EUROPAEUS")[1]["results"]] == ["165789"]
    code, data = run("search", "didymo", names=gbif(("Didymosphenia geminatum", "Didymo")))
    assert [r["scientific_name"] for r in data["results"]] == ["Didymosphenia geminata"]
    code, data = run("search", "gorse", names=gbif(("Exapion ulicis", "Gorse weevil"), ("Ulex europaeus", "Gorse")))
    assert [r["id"] for r in data["results"]] == ["165789"] and data["results"][0]["common_name_exact"]
    assert run("search", "linnaeus")[1]["results"] == []  # an author, not a species
    code, data = run("search", "kiwi", names=gbif(("Apteryx mantelli", "Kiwi")))
    assert code == 0 and data["results"] == [] and "Apteryx mantelli" in data["meta"]["warnings"][0] and not data["meta"]["partial"]
    code, data = run("search", "wasp", names=gbif(("Halictus nevadensis", "wasp"), end=False))
    assert data["results"] == [] and data["meta"]["partial"] and "may be missing" in data["meta"]["warnings"][0]
    code, data = run("search", "gorse", names=[gbif(end=False), gbif(("Ulex europaeus", "Gorse"))])
    assert len(data["results"]) == 1 and not data["meta"]["partial"]
    down = cli.nzfetch.FetchError("timed out")
    assert run("search", "gorse", names=down)[0] == 5
    code, data = run("search", "didymo", names=down)
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 1

    # Filters, paging and refused values.
    assert all(r["invasive_label"] == "invasive" for r in run("list", "--label", "invasive")[1]["results"])
    counts = [run("list", "--label", x)[1]["meta"]["matched"] for x in ("invasive", "unlabelled", "any")]
    assert counts[0] + counts[1] == counts[2] and min(counts) > 0
    assert all("marine" in r["habitats"] for r in run("list", "--habitat", "Marine")[1]["results"])
    assert {r["class"] for r in run("list", "--taxon", "mammals")[1]["results"]} == {"Mammalia"}
    assert run("list", "--habitat", "terrestrial", "--taxon", "chromista", "--label", "invasive")[1]["results"] == []
    one, two = run("list", "--limit", "6")[1], run("list", "--limit", "6", "--offset", "6")[1]
    assert one["meta"]["next_offset"] == 6 and "Showing 6 of 11" in one["meta"]["warnings"][0] and two["meta"]["next_offset"] is None
    assert len({r["id"] for r in one["results"] + two["results"]}) == 11
    for bad in (("search", "ab"), ("search", "!!!"), ("list", "--habitat", "sky"), ("list", "--taxon", "Mars"), ("list", "--limit", "0"),
                ("list", "--offset", "11"), ("list", "--label", "bad"), ("nope",)):
        assert run(*bad)[0] == 2, bad
    code, data = run("summary")
    assert data["results"][0]["species_records"] == 11 and data["results"][0]["labelled_invasive"] == counts[0]

    # Odd records are named and counted, the rest still answer.
    broken = FILES["taxon.txt"].replace("165789\t165789\t", "165789\t", 1)
    code, data = run("list", raw=pack(taxon=broken))
    assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1 and len(data["results"]) == 10
    for changes in ({"speciesprofile": FILES["speciesprofile.txt"] + "165789\tnull\tmarine\n"},
                    {"distribution": FILES["distribution.txt"].replace("165789\t", "165789\textra\t")},
                    {"taxon": FILES["taxon.txt"] + next(line for line in FILES["taxon.txt"].splitlines() if line.startswith("165789")) + "\n"}):
        data = run("list", raw=pack(**changes))[1]
        assert data["meta"]["partial"] and len(data["results"]) == 10 and all(r["id"] != "165789" for r in data["results"])
    blank = FILES["taxon.txt"].replace("Plantae\t", "\t", 1)
    summary = run("summary", raw=pack(taxon=blank))[1]["results"][0]
    assert summary["by_kingdom"]["not stated"] == 1
    lost = "\n".join(line for line in FILES["speciesprofile.txt"].splitlines() if not line.startswith("165491")) + "\n"
    assert run("list", raw=pack(speciesprofile=lost))[1]["meta"]["skipped"] == [next(
        f"line {n} (Mustela erminea)" for n, line in enumerate(FILES["taxon.txt"].splitlines(), 1) if line.startswith("165491"))]
    assert "days old" in run("list", today=date(2029, 6, 1))[1]["meta"]["warnings"][0]

    # Changed, cut or refused downloads are errors, never an empty list.
    for raw in (b"", b"<html>", pack()[:-40], pack(taxon=FILES["taxon.txt"].splitlines()[0] + "\n"),
                pack(speciesprofile=FILES["speciesprofile.txt"].replace("isInvasive", "flag")), pack(eml="<eml/>")):
        assert run("list", raw=raw)[0] == 6
    assert run("list", error=down)[0] == 5
    code, data = run("list", error=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"


def main() -> int:
    fixtures()
    print("[PASS] checklist fixture, names, filters, paging, odd records and changed downloads")
    failed = 0
    for args, check in ((["search", "Ulex europaeus"], "Ulex europaeus"), (["search", "stoat"], "Mustela erminea")):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        if code in (4, 5):
            print(f"[SKIP] live {' '.join(args)}: {data['error']['message']}")
        elif code or check not in [r["scientific_name"] for r in data["results"]]:
            print(f"[FAIL] live {' '.join(args)}: {data.get('error')}")
            failed = 1
        else:
            print(f"[PASS] live {' '.join(args)}: {check}, checklist v{data['meta']['checklist_version']} of {data['meta']['latest_data']}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
