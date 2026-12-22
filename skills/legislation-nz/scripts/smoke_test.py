#!/usr/bin/env python3
from __future__ import annotations

import json
import importlib.util
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"
XML_PROBE = "https://www.legislation.govt.nz/act/public/1990/109/en/latest.xml/"


def run(args: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    child_env = os.environ.copy()
    if env:
        child_env.update(env)
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=90,
        env=child_env,
    )


def parse_json(args: list[str]) -> dict:
    result = run(args)
    if result.returncode != 0:
        try:
            error = json.loads(result.stdout)
        except json.JSONDecodeError:
            error = {}
        error_code = error.get("error", "")
        error_text = " ".join([error_code, result.stderr, error.get("message", "")])
        if "upstream_" in error_text or "bot-protection" in error_text:
            print(f"[SKIP] upstream unavailable for {' '.join(args)}: {error_text.strip()[:300]}")
            raise SystemExit(0)
        raise AssertionError(
            f"command failed: {' '.join(args)}\nstdout: {result.stdout[:400]}\nstderr: {result.stderr[:400]}"
        )
    return json.loads(result.stdout)


def parse_json_error(args: list[str], *, env: dict[str, str] | None = None) -> dict:
    result = run(args, env=env)
    if result.returncode == 0:
        raise AssertionError(f"expected failure for {' '.join(args)}")
    if "Traceback" in result.stderr:
        raise AssertionError(f"unexpected traceback for {' '.join(args)}: {result.stderr[:400]}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"expected JSON error for {' '.join(args)}\nstdout: {result.stdout[:400]}\nstderr: {result.stderr[:400]}"
        ) from exc


def check(name: str, fn) -> bool:
    try:
        outcome = fn()
        if outcome is False:
            raise AssertionError("check returned False")
        print(f"[PASS] {name}")
        return True
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {name}\n  error: {exc}")
        return False


def upstream_available() -> bool:
    try:
        req = urllib.request.Request(
            XML_PROBE,
            headers={
                "User-Agent": "thecolab-ai-legislation-nz-smoke/1.0",
                "Accept": "application/xml,text/xml",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read(256)
            if resp.status == 200 and b"<act" in body:
                return True
            print(
                f"[SKIP] legislation.govt.nz XML endpoint returned HTTP {resp.status} "
                "without XML body (possible bot protection)"
            )
            return False
    except Exception as exc:  # noqa: BLE001
        print(f"[SKIP] legislation.govt.nz XML endpoint unavailable: {exc}")
        return False


def test_fixture_legislation_parsers() -> bool:
    spec = importlib.util.spec_from_file_location("legislation_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    ref = cli.parse_ref("1990/109")
    feed = cli.parse_atom_feed(b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Example Act</title><link href="https://www.legislation.govt.nz/act/public/1990/109/en/latest/"/><updated>2026-01-02T00:00:00Z</updated><summary>Updated text</summary></entry></feed>''')
    return ref["year"] == "1990" and ref["number"] == "109" and feed[0]["title"] == "Example Act"


def test_fixture_all_sections_separates_schedule_clauses() -> bool:
    import xml.etree.ElementTree as ET

    spec = importlib.util.spec_from_file_location("legislation_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    xml_doc = b"""<?xml version="1.0" encoding="utf-8"?>
    <act year="1993" act.no="105" date.as.at="2025-07-01">
      <cover><title>Companies Act 1993</title></cover>
      <body>
        <part>
          <prov id="DLM320001"><label>1</label><heading>Short Title</heading><prov.body><p>Body s1</p></prov.body></prov>
          <prov id="DLM320102"><label>7</label><heading>Control defined</heading><prov.body><p>Body s7</p></prov.body></prov>
        </part>
      </body>
      <schedule.group>
        <schedule id="DLM323200">
          <label>1</label><heading>Proceedings at meetings of shareholders</heading>
          <schedule.provisions>
            <prov id="DLM323201"><label>1</label><heading>Chairperson</heading><prov.body><p>Sch 1 cl 1</p></prov.body></prov>
            <prov id="DLM323299"><label>7</label><heading>Postal votes</heading><prov.body><p>Sch 1 cl 7</p></prov.body></prov>
          </schedule.provisions>
        </schedule>
        <schedule id="DLM323700">
          <label>7</label><heading>Preferential claims</heading>
          <schedule.provisions>
            <prov id="DLM323701"><label>1</label><heading>Priority of payments</heading><prov.body><p>Sch 7 cl 1</p></prov.body></prov>
            <prov id="DLM323707"><label>7</label><heading>Definitions</heading><prov.body><p>Sch 7 cl 7</p></prov.body></prov>
          </schedule.provisions>
        </schedule>
      </schedule.group>
    </act>
    """
    root = ET.fromstring(xml_doc)
    rows, total = cli.section_rows(root, limit=None)
    assert total == 6 and len(rows) == 6, (total, rows)

    labels = [row["label"] for row in rows]
    assert len(labels) == len(set(labels)), f"duplicate labels in --all-sections: {labels}"
    assert labels == [
        "1",
        "7",
        "Schedule 1 clause 1",
        "Schedule 1 clause 7",
        "Schedule 7 clause 1",
        "Schedule 7 clause 7",
    ], labels

    by_id = {row["xml_id"]: row for row in rows}
    assert by_id["DLM320102"]["kind"] == "section"
    assert "schedule" not in by_id["DLM320102"]
    assert by_id["DLM323299"]["kind"] == "schedule-clause"
    assert by_id["DLM323299"]["schedule"] == "Schedule 1"
    assert by_id["DLM323701"]["kind"] == "schedule-clause"
    assert by_id["DLM323701"]["schedule"] == "Schedule 7"

    # Qualified labels emitted by section_rows must round-trip through find_section.
    for row in rows:
        found = cli.find_section(root, row["label"])
        assert found is not None and found.attrib.get("id") == row["xml_id"], (row, found)
    return True


if not check("fixture legislation reference and Atom parsing", test_fixture_legislation_parsers):
    raise SystemExit(1)

if not check("fixture get-act --all-sections separates body sections and schedule clauses", test_fixture_all_sections_separates_schedule_clauses):
    raise SystemExit(1)


if not upstream_available():
    raise SystemExit(0)


results: list[bool] = []

results.append(
    check(
        "--help exits 0",
        lambda: (
            run(["--help"]).returncode == 0
            and "get-section" in run(["--help"]).stdout
            and "list-bills" in run(["--help"]).stdout
        ),
    )
)


def test_get_section() -> None:
    data = parse_json(["get-section", "1990/109", "5", "--json"])
    assert data["command"] == "get-section"
    assert data["status"] == "ok"
    assert data["act"]["title"] == "New Zealand Bill of Rights Act 1990"
    assert data["section"]["label"] == "5"
    assert "demonstrably justified" in data["section"]["text"]
    assert data["section"]["source_url"].endswith("/latest/#DLM225501")


results.append(check("live get-section returns official section text", test_get_section))


def test_search() -> None:
    data = parse_json(["search", "Grocery Industry", "--type", "act", "--limit", "2", "--json"])
    assert data["command"] == "search"
    assert data["status"] == "ok"
    assert data["results"], data
    assert any("Grocery Industry Competition Act 2023" in item["title"] for item in data["results"])


results.append(check("live search parses keyless official result cards", test_search))


def test_regulation_search() -> None:
    data = parse_json(["search", "Animal Welfare", "--type", "regulation", "--limit", "10", "--json"])
    assert data["total"] and data["results"], "zero regulations about animal welfare means the search is broken"


results.append(check("live regulation search is not empty", test_regulation_search))


def test_regulation_by_number() -> None:
    data = parse_json(["get-section", "regulation 2020/174", "26A", "--json"])
    assert data["section"]["provision_status"] == "repealed", data["section"]


results.append(check("live regulation by number reports a repealed clause", test_regulation_by_number))


def test_versions() -> None:
    data = parse_json(["versions", "1990/109", "--json"])
    assert data["command"] == "versions"
    assert data["status"] == "ok"
    assert len(data["versions"]) >= 4
    assert data["versions"][0]["as_at"] == "2022-08-30"


results.append(check("live versions parses point-in-time versions", test_versions))


def test_list_bills() -> None:
    data = parse_json(["list-bills", "--limit", "2", "--json"])
    assert data["command"] == "list-bills"
    assert data["status"] == "ok"
    assert isinstance(data["results"], list)


results.append(check("live list-bills parses current bill search", test_list_bills))


def test_updates() -> None:
    data = parse_json(["updates", "--since", "1900-01-01", "--limit", "2", "--json"])
    assert data["command"] == "updates"
    assert data["status"] == "ok"
    assert isinstance(data["results"], list)
    assert data["source_url"]


results.append(check("live updates parses official feed", test_updates))


def test_api_key_required_json() -> None:
    data = parse_json_error(
        ["search", "test", "--source", "api", "--limit", "1", "--json"],
        env={"LEGISLATION_NZ_API_KEY": "", "PCO_API_KEY": ""},
    )
    assert data["command"] == "search"
    assert data["status"] == "error"
    assert data["error"] == "api_key_required"
    assert data["source_url"].endswith("/v0/works/")


results.append(check("api search key-required state is JSON", test_api_key_required_json))


def test_missing_section_edge() -> None:
    data = parse_json_error(["get-section", "1990/109", "9999", "--json"])
    assert data["error"] == "not_found"
    assert "section 9999 not found" in data["message"]


results.append(check("missing section edge case is clear", test_missing_section_edge))


if all(results):
    print("All tests passed.")
    raise SystemExit(0)

print(f"{results.count(False)} test(s) failed.")
raise SystemExit(1)
