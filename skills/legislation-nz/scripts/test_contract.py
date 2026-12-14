#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def check_all_sections_unique_labels() -> None:
    cli_path = SKILL_DIR / "scripts" / "cli.py"
    spec = importlib.util.spec_from_file_location("legislation_nz_cli_contract", cli_path)
    assert spec is not None and spec.loader is not None
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    xml_doc = b"""<?xml version="1.0" encoding="utf-8"?>
    <act year="1993" act.no="105" date.as.at="2025-07-01">
      <cover><title>Companies Act 1993</title></cover>
      <body>
        <prov id="DLM320102"><label>7</label><heading>Control defined</heading><prov.body><p>Body s7</p></prov.body></prov>
      </body>
      <schedule.group>
        <schedule id="DLM323200">
          <label>1</label><heading>Meetings</heading>
          <schedule.provisions>
            <prov id="DLM323299"><label>7</label><heading>Postal votes</heading><prov.body><p>Sch 1 cl 7</p></prov.body></prov>
          </schedule.provisions>
        </schedule>
        <schedule id="DLM323700">
          <label>7</label><heading>Preferential claims</heading>
          <schedule.provisions>
            <prov id="DLM323707"><label>7</label><heading>Definitions</heading><prov.body><p>Sch 7 cl 7</p></prov.body></prov>
          </schedule.provisions>
        </schedule>
      </schedule.group>
    </act>
    """
    rows, total = cli.section_rows(ET.fromstring(xml_doc), limit=None)
    assert total == 3
    labels = [row["label"] for row in rows]
    assert len(labels) == len(set(labels)), f"duplicate labels in --all-sections payload: {labels}"
    assert [row.get("kind") for row in rows] == ["section", "schedule-clause", "schedule-clause"]
    assert rows[1].get("schedule") == "Schedule 1"
    assert rows[2].get("schedule") == "Schedule 7"


def check_heading_only_schedule_provisions_no_parent_label() -> None:
    cli_path = SKILL_DIR / "scripts" / "cli.py"
    spec = importlib.util.spec_from_file_location("legislation_nz_cli_contract", cli_path)
    assert spec is not None and spec.loader is not None
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    xml_doc = b"""<?xml version="1.0" encoding="utf-8"?>
    <act year="1993" act.no="105" date.as.at="2025-07-01">
      <cover><title>Example Act</title></cover>
      <schedule.group>
        <schedule id="DLM100">
          <label>1</label><heading>Forms</heading>
          <schedule.provisions>
            <prov id="DLM101"><heading>a</heading><prov.body><p>First</p></prov.body></prov>
            <prov id="DLM102"><heading>b</heading><prov.body><p>Second</p></prov.body></prov>
            <prov id="DLM103"><label>1</label><heading>c</heading><prov.body><p>Third</p></prov.body></prov>
          </schedule.provisions>
        </schedule>
      </schedule.group>
    </act>
    """
    root = ET.fromstring(xml_doc)
    rows, total = cli.section_rows(root, limit=None)
    assert total == 3, (total, rows)
    assert rows[0]["label"] is None, f"heading-only schedule prov must not borrow parent label: {rows[0]}"
    assert rows[1]["label"] is None, f"heading-only schedule prov must not borrow parent label: {rows[1]}"
    assert rows[0]["schedule"] == "Schedule 1" and rows[1]["schedule"] == "Schedule 1"
    assert rows[0]["kind"] == "schedule-clause" and rows[1]["kind"] == "schedule-clause"
    assert rows[2]["label"] == "Schedule 1 clause 1"
    non_null_labels = [row["label"] for row in rows if row["label"] is not None]
    assert len(non_null_labels) == len(set(non_null_labels)), non_null_labels
    for row in rows:
        if row["label"] is not None:
            found = cli.find_section(root, row["label"])
            assert found is not None and found.attrib.get("id") == row["xml_id"], (row, found)
    # section_payload for a heading-only schedule provision must also avoid parent label.
    act = {"source_url": "https://www.legislation.govt.nz/act/public/1993/105/en/latest/"}
    heading_only_prov = root.find(".//prov[@id='DLM101']")
    assert heading_only_prov is not None
    payload = cli.section_payload(heading_only_prov, act, root)
    assert payload["label"] is None, payload
    assert payload["schedule"] == "Schedule 1"


if __name__ == "__main__":
    code = run_contract_test(SKILL_DIR)
    if code != 0:
        raise SystemExit(code)
    check_all_sections_unique_labels()
    check_heading_only_schedule_provisions_no_parent_label()
    print("[PASS] contract all-sections separates body sections and schedule clauses without duplicate labels")
    raise SystemExit(0)
