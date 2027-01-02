#!/usr/bin/env python3
"""Exercise the restricted entry interval list offline, on three pages of WorkSafe's own PDF."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
import pdf_pieces
from contract_test import audit_skill
from testkit import FIXTURES, check_failures, fixture, run

LIVE = ["find", "mancozeb", "--crop", "grapes"]
PDF = "restricted-entry-intervals-for-pesticides-full-list/latest/"


def with_text(blob: bytes, old: str, new: str, argv: list[str], site: dict, code: int = 0) -> dict:
    """The answer when one run of text in the PDF reads differently."""
    held = pdf_pieces.pieces(blob)
    changed = [piece._replace(text=piece.text.replace(old, new)) for piece in held]
    assert changed != held, old
    with patch.object(pdf_pieces, "pieces", return_value=changed):
        return run(argv, site, code)


def check_fixtures() -> None:
    blob = (FIXTURES / "rei-pages-1-2-4.pdf").read_bytes()
    site = {cli.PAGE: fixture("rei-page.html"), PDF: blob}
    whole = run(["list", "--limit", "0"], site)
    meta = whole["meta"]
    assert meta["matched"] == 48 and meta["latest_data"] == "2025-07" and meta["page_modified"] == "2026-02-26" and not meta["partial"]
    assert whole["results"][0] == {
        "approval_number": "HSR000734", "substance": "Emulsifiable concentrate containing 18 g/litre abamectin (Substance A)",
        "active": "abamectin", "intervals": [{"as_published": "Apples, pears 4 days", "crop": "Apples, pears", "interval": "4 days"}],
        "page": 1, "decision_documents": []}
    assert {i["interval"] for r in whole["results"] for i in r["intervals"]} >= {"24 hrs", "Until dry", "until dry", "68 days", None}

    carbaryl = run(["find", "hsr000680"], site)["results"][0]
    assert len(carbaryl["intervals"]) == 9  # a cell of nine lines
    bare = carbaryl["intervals"][1]
    assert bare["as_published"] == "Stonefruit and tamarillos 13" and bare["interval"] is None and "no unit" in bare["note"]
    fluro = run(["find", "fluro"], site)["results"][0]
    assert fluro["intervals"][0]["interval"].startswith("13 days for greenhouse use") and fluro["intervals"][0]["crop"] is None
    assert "amended 28 May 2025" in fluro["decision_documents"][0]["title"] and "superseded" not in json.dumps(whole)
    assert "alpha-cypermethrin" in run(["find", "fury"], site)["results"][0]["active"]

    # An interval with no crop covers every crop, so it must not disappear when a crop is asked for.
    acephate = run(["find", "acephate", "--crop", "avocados"], site)
    assert acephate["meta"]["crop_matches"] == {"named": 1, "general": 4, "not named": 0}
    assert acephate["results"][0]["crop_lines"] == ["Avocado 21 days"] and acephate["results"][1]["crop_lines"] == ["68 days"]
    other = run(["find", "danadim", "--crop", "kiwifruit"], site)["results"][0]
    assert other["crop_match"] == "general" and other["crop_lines"] == ["Other crops until dry"]
    unnamed = run(["find", "abba", "--crop", "grapes"], site)["results"][0]
    assert unnamed["crop_match"] == "not named" and unnamed["crop_lines"] == [] and unnamed["intervals"]
    stone, joined = run(["find", "--crop", "stone fruit"], site), run(["find", "--crop", "stonefruit"], site)
    assert stone["results"] == joined["results"] and "Stone fruit 1 day" in json.dumps(stone["results"])
    assert run(["find", "--crop", "pea"], site)["meta"]["crop_matches"]["named"] == 0  # not 'pears'
    assert run(["find", "--crop", "tomato"], site)["meta"]["crop_matches"] == run(["find", "--crop", "tomatoes"], site)["meta"]["crop_matches"]

    berry = run(["find", "HSR000680", "--crop", "strawberry"], site)["results"][0]
    assert berry["crop_lines"] == ["Strawberries 12 days"]
    none = run(["find", "roundup"], site)
    assert none["results"] == [] and "HSR number" in none["meta"]["no_match_note"]
    for bad in (["find"], ["find", "-"], ["find", "--crop", " "], ["find", "x", "--limit", "many"], ["list", "extra"]):
        run(bad, site, 2)

    odd = with_text(blob, "HSR100716", "HSR10", ["list", "--limit", "0"], site)["meta"]
    assert odd["partial"] and odd["matched"] == 47 and "Tripsol" in odd["skipped"][0]
    blank = with_text(blob, "HSR100716", "", ["list", "--limit", "0"], site)
    assert blank["meta"]["partial"] and "Tripsol" in blank["meta"]["skipped"][0]
    assert "Tripsol" not in json.dumps(blank["results"])
    ahead = fixture("rei-page.html").replace("HSR101178", "HSR999999")
    late = run(["list"], {**site, cli.PAGE: ahead})["meta"]["decisions_not_in_list"]
    assert any("HSR999999" in d["title"] for d in late)
    run(["list"], {**site, PDF: blob[:9000]}, 6)
    run(["list"], {**site, PDF: b"<html>sorry</html>"}, 6)
    with_text(blob, "ACTIVE", "AGENTS", ["list"], site, 6)
    run(["list"], {**site, cli.PAGE: fixture("rei-page.html").replace("full-list", "old-list")}, 6)
    try:
        pdf_pieces.pieces(blob.replace(b"/Root", b"/Encrypt 1 0 R /Root"))
        raise AssertionError("an encrypted file was read")
    except pdf_pieces.PdfError as exc:
        assert "encrypted" in str(exc)
    check_failures(["find", "abamectin"])


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    report["checks"].append("source_fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
