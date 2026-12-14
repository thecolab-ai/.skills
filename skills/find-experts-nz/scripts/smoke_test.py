#!/usr/bin/env python3
"""Smoke tests for find-experts-nz (OpenAlex + ORCID, stdlib only)."""

from __future__ import annotations

import json
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def is_network_skip(result: subprocess.CompletedProcess[str]) -> bool:
    text = (result.stdout + result.stderr).lower()
    return result.returncode == 2 and (
        "network error" in text or "blocked" in text or "upstream" in text
    )


def test(name: str, fn) -> object:
    try:
        outcome = fn()
        if outcome == "skip":
            print(f"[SKIP] {name}")
            return "skip"
        status = "PASS" if outcome else "FAIL"
        print(f"[{status}] {name}")
        return bool(outcome)
    except Exception as e:  # noqa: BLE001
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


def test_help():
    result = run(["--help"], timeout=20)
    return (
        result.returncode == 0
        and "search" in result.stdout
        and "topics" in result.stdout
        and "institutions" in result.stdout
        and "orcid" in result.stdout
    )


def test_search_requires_topic():
    result = run(["search"], timeout=20)
    return result.returncode != 0  # argparse error, no network


def test_topics():
    result = run(["topics", "aged care", "--limit", "3", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "topics" and data.get("count", 0) > 0


def test_search():
    result = run(["search", "honey bee varroa", "--limit", "5", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return (
        data.get("kind") == "expert-search"
        and data.get("country") == "NZ"
        and isinstance(data.get("experts"), list)
    )


def test_search_wikidata():
    # WDQS rate-limits hard; the source soft-fails, so accept an empty list too.
    result = run(["search", "gerontology", "--source", "wikidata", "--limit", "4", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("sources_used") == ["wikidata"] and isinstance(data.get("experts"), list)


def test_search_crossref():
    result = run(["search", "honey bee varroa", "--source", "crossref", "--limit", "4", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("sources_used") == ["crossref"] and isinstance(data.get("experts"), list)


def test_institutions():
    result = run(["institutions", "otago", "--limit", "3", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "institutions" and data.get("count", 0) > 0


def test_search_by_institution():
    # University of Otago (I80281795) — stable OpenAlex institution id.
    result = run(["search", "aged care", "--institution", "I80281795",
                  "--limit", "3", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("sources_used") == ["openalex"] and isinstance(data.get("experts"), list)


def test_orcid():
    # Phil Lester (Victoria University of Wellington) — stable public ORCID record.
    result = run(["orcid", "0000-0002-1801-5687", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "orcid-record" and data.get("orcid") == "0000-0002-1801-5687"


def test_unis():
    result = run(["unis", "--json"], timeout=20)
    if result.returncode != 0:
        return False
    d = json.loads(result.stdout)
    slugs = [u["slug"] for u in d.get("universities", [])]
    return d.get("kind") == "universities" and "auckland" in slugs and "massey" in slugs


def test_directory_auckland():
    result = run(["directory", "aged care", "--uni", "auckland", "--limit", "3", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    d = json.loads(result.stdout)
    return d.get("kind") == "university-experts" and isinstance(d.get("experts"), list)


def test_directory_massey_no_contact():
    result = run(["directory", "milk", "--uni", "massey", "--limit", "3", "--json"])
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        return False
    low = result.stdout.lower()
    if "@massey" in low or '"email"' in low or '"phone"' in low:
        print("  LEAK: contact detail present in output")
        return False
    d = json.loads(result.stdout)
    return d.get("university") == "Massey University"


def test_directory_todo_refused():
    result = run(["directory", "x", "--uni", "otago"], timeout=20)
    return result.returncode == 1 and "wired up" in (result.stdout + result.stderr)


def test_registers():
    result = run(["registers", "--json"], timeout=20)
    if result.returncode != 0:
        return False
    d = json.loads(result.stdout)
    slugs = [r["slug"] for r in d.get("registers", [])]
    return d.get("kind") == "registers" and {"pgdb", "legalaid", "irpnz", "mcnz"} <= set(slugs)


def _register_case(which, query):
    result = run(["register", query, "--which", which, "--limit", "3", "--json"], timeout=90)
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  {which} stderr: {result.stderr.strip()}")
        return False
    # Contact details must never leak.
    low = result.stdout.lower()
    if re.search(r'[a-z0-9._]+@[a-z]|"email"|phone', low):
        print(f"  {which} LEAK: contact detail in output")
        return False
    d = json.loads(result.stdout)
    return d.get("kind") == "register-experts" and isinstance(d.get("experts"), list)


def test_register_pgdb():
    return _register_case("pgdb", "smith")


def test_register_mcnz():
    result = run(["register", "smith", "--which", "mcnz", "--limit", "3", "--json"], timeout=90)
    if is_network_skip(result):
        return "skip"
    if result.returncode != 0:
        print(f"  mcnz stderr: {result.stderr.strip()}")
        return False
    low = result.stdout.lower()
    if re.search(r'[a-z0-9._]+@[a-z]|"email"|phone', low):
        print("  mcnz LEAK: contact detail in output")
        return False
    d = json.loads(result.stdout)
    experts = d.get("experts") or []
    return (
        d.get("kind") == "register-experts"
        and (d.get("total_available") or 0) > 0
        and len(experts) > 0
        and all("smith" in (e.get("name") or "").lower() for e in experts)
    )


def test_register_legalaid():
    return _register_case("legalaid", "family")


def test_register_irpnz():
    return _register_case("irpnz", "nutrient")


def test_register_unknown():
    result = run(["register", "x", "--which", "nope"], timeout=20)
    return result.returncode == 1


def load_cli():
    spec = importlib.util.spec_from_file_location("find_experts_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    return cli


def test_fixture_expert_merge():
    cli = load_cli()
    expert = cli.new_expert("Aroha Example")
    cli.add_work(expert, "Freshwater research", 2025, "10.1/example", ["University of Example"], "openalex")
    assert expert["matching_works"] == 1 and expert["latest_year"] == 2025 and expert["institutions"] == ["University of Example"]

    # Affiliation year spans must be ascending and not duplicate single years.
    assert cli.affiliation_year_span([2000]) == [2000]
    assert cli.affiliation_year_span([2025, 2024, 2005]) == [2005, 2025]
    assert cli.affiliation_year_span([]) == []

    # MCNZ parser must match "practitioners" summary wording and unescape href/name.
    sample = {
        "content": {
            "update": {
                "#search-results-summary": "<p>198 practitioners found matching &#39;smith&#39;</p>",
                "#search-results-wrap": (
                    '<div class="b-search-register-tile b-grid-list__list-item">'
                    '<a href="/registration/registers-of-doctors-and-physician-associates/doctor/jane-smith/?a=1&amp;b=2" class="title-link">Jane &amp; Smith</a>'
                    '<li class="b-doctor-detail__content-speciality">General Practice</li>'
                    '<li class="b-doctor-detail__content-status">Practising</li>'
                    '<li class="b-doctor-detail__content-location">Wellington</li>'
                    '</div>'
                ),
            }
        }
    }
    rows, total = cli.parse_mcnz_page(sample, limit=5)
    assert total == 198, f"expected 198, got {total}"
    assert len(rows) == 1 and rows[0]["name"] == "Jane & Smith"
    assert "&amp;" not in (rows[0]["profile_url"] or "")

    # Duplicate works across sources must not duplicate sample_works entries or inflate matching_works,
    # even when overlap exceeds the 3-item sample_works cap.
    a = {"aroha": cli.new_expert("Aroha Example")}
    b = {"aroha": cli.new_expert("Aroha Example")}
    cli.add_work(a["aroha"], "Freshwater", 2025, "https://example.invalid/10.1/x", ["UoA"], "openalex")
    cli.add_work(b["aroha"], "Freshwater", 2025, "10.1/x", ["UoA"], "crossref")
    merged = cli.merge_experts(a, b)["aroha"]
    assert len(merged["sample_works"]) == 1, merged["sample_works"]
    assert merged["matching_works"] == 1, merged["matching_works"]

    # Four-work overlap across two sources must deduplicate to matching_works == 4 (not 5),
    # while still emitting at most 3 sample_works and remaining JSON-serializable.
    oa = {"aroha": cli.new_expert("Aroha Example")}
    cr = {"aroha": cli.new_expert("Aroha Example")}
    for i in range(1, 5):
        cli.add_work(oa["aroha"], f"River study {i}", 2020 + i, f"https://example.invalid/10.1234/nz.{i}", ["UoA"], "openalex")
    for i in (4, 2, 1, 3):
        cli.add_work(cr["aroha"], f"River study {i}", 2020 + i, f"10.1234/NZ.{i}", ["UoA"], "crossref")
    merged_four = cli.merge_experts(oa, cr)["aroha"]
    assert merged_four["matching_works"] == 4, f"expected deduplicated matching_works == 4, got {merged_four['matching_works']}"
    assert len(merged_four["sample_works"]) == 3, merged_four["sample_works"]
    assert not any(k.startswith("_") for k in merged_four), f"internal key leaked: {merged_four.keys()}"
    json.dumps(merged_four)

    # Four overlapping works plus one distinct fifth work in the second source must yield 5.
    cli.add_work(cr["aroha"], "River study 5", 2026, "10.1234/nz.5", ["UoA"], "crossref")
    merged_five = cli.merge_experts(oa, cr)["aroha"]
    assert merged_five["matching_works"] == 5, f"expected 5 unique works, got {merged_five['matching_works']}"
    assert len(merged_five["sample_works"]) == 3, merged_five["sample_works"]

    # Same-title DOI-less works from different years in one source must remain distinct (count 2),
    # while a same-title, same-year DOI-less work from another source still deduplicates across sources.
    src1 = {"aroha": cli.new_expert("Aroha Example")}
    cli.add_work(src1["aroha"], "Annual Freshwater Report", 2023, None, ["UoA"], "openalex")
    cli.add_work(src1["aroha"], "Annual Freshwater Report", 2025, None, ["UoA"], "openalex")
    assert src1["aroha"]["matching_works"] == 2, f"expected 2 works for 2023 & 2025, got {src1['aroha']['matching_works']}"
    assert len(src1["aroha"]["sample_works"]) == 2, src1["aroha"]["sample_works"]
    src2 = {"aroha": cli.new_expert("Aroha Example")}
    cli.add_work(src2["aroha"], "Annual Freshwater Report", 2025, None, ["UoA"], "crossref")
    merged_doiless = cli.merge_experts(src1, src2)["aroha"]
    assert merged_doiless["matching_works"] == 2, f"expected cross-source dedupe to keep 2 works, got {merged_doiless['matching_works']}"
    assert len(merged_doiless["sample_works"]) == 2, merged_doiless["sample_works"]
    return True


def test_fixture_work_identity():
    cli = load_cli()
    title = "Kōwhai Genetics in the Upper Waiau"
    undated = (title, None, None)
    dated = (title, 2025, None)
    earlier = (title, 2023, None)
    for name, sources, expected in (
        ("different years in one source", [[earlier, dated]], 2),
        ("same title and year with case and spacing variants",
         [[dated], [("  " + title.upper().replace(" ", "   ") + " ", 2025, None)]], 1),
        ("same DOI with differing year, title and formatting",
         [[(title, 2025, "https://example.invalid/10.1234/KOWHAI")], [("Updated title", 2024, " DOI:10.1234/kowhai ")]], 1),
        ("known year followed by omitted year", [[dated], [undated]], 1),
        ("omitted year followed by known year", [[undated], [dated]], 1),
        ("undated copy between two distinct known years", [[earlier], [undated], [dated]], 2),
        ("undated and dated in one source followed by an earlier edition", [[undated, dated], [earlier]], 2),
    ):
        maps = []
        for i, works in enumerate(sources):
            expert = cli.new_expert("Aroha Example")
            for work in works:
                cli.add_work(expert, *work, [], str(i))
            maps.append({"aroha": expert})
        result = cli.merge_experts(*maps)["aroha"]
        assert result["matching_works"] == expected, (name, result)
        assert len(result["sample_works"]) == expected, (name, result)
        if undated in [work for works in sources for work in works]:
            assert all(work["year"] for work in result["sample_works"]), (name, result)
    return True


def main() -> int:
    results = [
        test("fixture DOI and title/year identity", test_fixture_work_identity),
        test("fixture expert work normalization, MCNZ parser, and year spans", test_fixture_expert_merge),
        test("contract help lists subcommands", test_help),
        test("contract search requires a topic", test_search_requires_topic),
        test("live topics resolves ids", test_topics),
        test("live search returns NZ experts", test_search),
        test("live crossref source search", test_search_crossref),
        test("live wikidata source search", test_search_wikidata),
        test("live institutions resolve", test_institutions),
        test("live search by institution", test_search_by_institution),
        test("contract unis lists auckland+massey", test_unis),
        test("live directory auckland", test_directory_auckland),
        test("live directory massey, no contact leak", test_directory_massey_no_contact),
        test("contract directory todo uni refused", test_directory_todo_refused),
        test("contract registers lists the four", test_registers),
        test("live register pgdb (trades)", test_register_pgdb),
        test("live register mcnz (doctors)", test_register_mcnz),
        test("live register legalaid (lawyers)", test_register_legalaid),
        test("live register irpnz (rural)", test_register_irpnz),
        test("contract register unknown errors", test_register_unknown),
        test("live orcid record fetch", test_orcid),
    ]
    passed = sum(1 for r in results if r is True)
    skipped = sum(1 for r in results if r == "skip")
    failed = sum(1 for r in results if r is False)
    print(f"\n{passed} passed, {skipped} skipped, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
