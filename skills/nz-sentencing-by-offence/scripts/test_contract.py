#!/usr/bin/env python3
"""Offline checks of the sentencing figures against trimmed copies of the real chart pages."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import FIXTURES, Source, ask, down, listed, nzfetch, search_page, tablekit  # noqa: E402

THEFT = "https://figure.nz/chart/StYXTkEPSsces6FX"
PAGES = {f"https://figure.nz/chart/{path.stem[6:]}": path.read_bytes() for path in FIXTURES.glob("chart-*.html")}


def asked(*args: str, change: dict | None = None, found: object = None, **kwargs) -> dict:
    return ask(*args, source=Source({**PAGES, **(change or {})}, listed() if found is None else found), **kwargs)


def check_fixture() -> None:
    reply = asked("sentences", "theft")
    assert {r["sentence"]: r["value"] for r in reply["results"]} == {
        "Imprisonment sentences": 867, "Community work": 859, "Monetary penalties": 610, "Community detention": 487, "Supervision": 478,
        "Intensive supervision": 364, "Home detention": 350, "Other": 196, "No sentence recorded": 108}
    meta = reply["meta"]
    assert meta["source_url"] == THEFT and meta["latest_data"] == "2025-12-31" and not meta["partial"] and meta["offence_code"] == "O07"
    assert meta["people_in_all"] == 4319 and "added up by this CLI" in " ".join(meta["notes"])  # 4,319 is also the total in the full table
    ages = asked("sentences", "Theft", "--by", "age")
    assert len(ages["results"]) == 10 and {"year": 2025, "offence": "theft", "age_group": "30-39", "gender": "Female", "value": 671, "unit": "people"} in ages["results"]
    # These pages leave out people of unknown gender, so no total is given.
    everyone = asked("sentences", "all offences")
    assert len(everyone["results"]) == 18 and "people_in_all" not in everyone["meta"] and "less than everyone" in " ".join(everyone["meta"]["notes"])
    assert asked("sentences", "total")["results"] == everyone["results"]
    assert "867 people" in asked("sentences", "theft", text=True)
    assert len(asked("sentences", "theft", "--limit", "3")["results"]) == 3

    names = asked("offences")
    assert len(names["results"]) == 64 and names["meta"]["latest_data"] == "2025-12-31"
    assert [r["offence"] for r in asked("offences", "--find", "burglary")["results"]] == ["burglary"]
    none = asked("offences", "--find", "piracy")
    assert none["results"] == [] and none["meta"]["empty_reason"]
    known = cli.charts(cli.TABLE.slug)["sentence"]
    assert "only by age" in asked("sentences", "murder", expected=2)["error"]["message"]
    assert set(cli.ALIASES.values()) <= set(known)
    for wrong in (["sentences", "piracy"], ["sentences", "sexual"], ["sentences", ""], ["sentences"], ["sentences", "theft", "--by", "region"],
                  ["sentences", "all offences", "--by", "age"], ["sentences", "murder"], ["sentences", "arson of", "--by", "age"], ["sentences", "theft", "--limit", "0"], ["offences", "--find", "!"]):
        asked(*wrong, expected=2)

    page = PAGES[THEFT]
    odd = asked("sentences", "theft", change={THEFT: page.replace(b"<td>859</td>", b"<td>n.a.</td>")})
    assert odd["meta"]["partial"] and "Community work" in odd["meta"]["skipped"][0] and len(odd["results"]) == 8 and "people_in_all" not in odd["meta"]
    for bad in (page.replace(b"for theft in", b"for arson in"), page.replace(b"Number of people", b"Percentage"), page.replace(b"<th>Sentence", b"<th>Region"),
                page.replace(b"Calendar Year", b"Period"), page.replace(b"/table/H1V", b"/table/X1V"), b"<html>Sorry</html>", b"", page[:600]):
        asked("sentences", "theft", change={THEFT: bad}, expected=6)
    asked("sentences", "theft", change={THEFT: nzfetch.Blocked("HTTP 403")}, expected=4)
    asked("sentences", "theft", change={THEFT: [down(), down(), down()]}, expected=5)
    assert asked("sentences", "theft", change={THEFT: [down(), page]})["results"] == reply["results"]
    for lost in (down(500), []):
        assert "newest edition" in " ".join(asked("sentences", "theft", found=lost)["meta"]["warnings"])
    with patch.object(tablekit, "new_zealand_today", lambda: tablekit.date(2028, 1, 1)):
        assert "later release" in " ".join(asked("sentences", "theft")["meta"]["warnings"])

    # A newer edition is found through the search, and its charts are read from its own pages.
    table = "https://figure.nz/table/NewEdition12345a"
    now = next(row for row in listed() if row["url_slug"] == cli.TABLE.slug)
    later = [now, {**now, "url_slug": "NewEdition12345a", "title": now["title"].replace("2025", "2026")}]
    charts = json.loads((FIXTURES / "chart-list.json").read_text(encoding="utf-8"))
    fresh = {f"{table}?types=g&page=1": search_page(charts[:4]), f"{table}?types=g&page=2": search_page(charts[4:]), f"{table}?types=g&page=3": search_page([]),
             THEFT: page.replace(b"H1VoRYQpm4kKVU7S", b"NewEdition12345a").replace(b"Year: 2025", b"Year: 2026")}
    with patch.object(cli, "LEAST", 3):
        moved = asked("sentences", "theft", found=later, change=fresh)
        assert moved["results"][0]["year"] == 2026 and moved["meta"]["latest_data"] == "2026-12-31"
        assert len(asked("offences", found=later, change=fresh)["results"]) == 5
    asked("sentences", "theft", found=later, change=fresh, expected=6)  # far fewer charts than there should be


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
