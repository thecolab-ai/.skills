#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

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


FIXTURES = SKILL_DIR / "tests" / "fixtures"
REG = "/secondary-legislation/pco-drafted/2020/174/en/"


def load_cli():
    spec = importlib.util.spec_from_file_location("legislation_nz_cli_contract", SKILL_DIR / "scripts" / "cli.py")
    assert spec is not None and spec.loader is not None
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    return cli


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def run_cli(argv: list[str], pages: dict[str, bytes]) -> tuple[int, dict]:
    """Run the CLI against trimmed real pages. Any other URL answers 404."""
    cli = load_cli()

    def fake_fetch(url: str, **_: object):
        parts = urllib.parse.urlsplit(url)
        if parts.path == "/items/":
            wanted = urllib.parse.parse_qs(parts.query).get("legislation_type", [""])[0]
            # What the live site does: an unknown type is not an error, just "no results".
            body = pages["/items/"] if wanted in {"", "secondary_legislation"} else b"<h2>Your title search for 'x' has returned no results</h2>"
            return body, "text/html", url
        if parts.path not in pages:
            raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")
        body = pages[parts.path]
        return body, "application/xml" if body.startswith(b"<regulation") else "text/html", url

    out, code = io.StringIO(), 0
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch), mock.patch.object(
        sys, "argv", ["cli.py", *argv, "--json"]
    ), mock.patch.dict("os.environ", {"LEGISLATION_NZ_API_KEY": "", "PCO_API_KEY": ""}), contextlib.redirect_stdout(out):
        try:
            cli.main()
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, json.loads(out.getvalue())


def regulation_pages() -> dict[str, bytes]:
    return {
        REG + "latest.xml/": fixture("regulation-2020-174-latest.xml"),
        REG + "2023-09-21.xml/": fixture("regulation-2020-174-2023-09-21.xml"),
        REG + "latest/versions/": fixture("versions-regulation.html"),
    }


def check_regulation_search_returns_results() -> None:
    for word in ("regulation", "secondary-legislation"):
        code, data = run_cli(["search", "Animal Welfare", "--type", word], {"/items/": fixture("search-regulations.html")})
        assert code == 0 and data["results"], f"regulation search returned nothing: {data}"
    assert data["total"] == 31 and data["complete"] is False, data
    assert [row["legal_status"] for row in data["results"]] == ["revoked", "in_force", "in_force"], data["results"]
    assert [row["agency_published"] for row in data["results"]] == [False, False, True], data["results"]


def check_search_drift_is_not_an_empty_success() -> None:
    for body in (b"<html><h1>New layout</h1></html>", b"<h2>Your title search for 'x' has returned 12 results</h2>"):
        code, data = run_cli(["search", "x"], {"/items/": body})
        assert code == 1 and data["error"] == "upstream_parse_error", data
    code, data = run_cli(["search", "x"], {"/items/": b"<h2>Your title search for 'x' has returned no results</h2>"})
    assert code == 0 and data["total"] == 0 and data["results"] == [] and data["complete"] is True, data


def check_regulation_by_number_with_status() -> None:
    code, data = run_cli(["get-section", "2020/174", "26A"], regulation_pages())
    assert code == 0, f"a regulation number must not be looked up as an Act only: {data}"
    section = data["section"]
    assert section["provision_status"] == "repealed" and section["text"] == "", section
    assert section["last_change"]["operation"] == "revoked" and section["last_change"]["date"] == "2024-10-25", section
    assert section["as_at"] == "2026-10-08" and data["act"]["number"] == "174", data
    for argv in (["get-section", "LI 2020/174", "26"], ["get-section", "2020/174", "26", "--type", "regulation"]):
        code, data = run_cli(argv, regulation_pages())
        assert code == 0 and data["section"]["provision_status"] == "in_force", data
        assert data["section"]["last_change"]["operation"] == "replaced", data
        assert "at least 5 m away" in data["section"]["text"], data
    code, data = run_cli(["get-section", "2020/999", "1"], regulation_pages())
    assert code == 1 and data["error"] == "not_found", data


def check_status_is_never_guessed() -> None:
    pages = regulation_pages()
    del pages[REG + "latest/versions/"]
    code, data = run_cli(["get-section", "2020/174", "26"], pages)
    assert code == 0 and data["section"]["provision_status"] == "unknown", data
    # The whole instrument revoked: clause text is still there, but it is not law.
    pages[REG + "latest/versions/"] = fixture("versions-regulation.html").replace(b"In force", b"Revoked")
    code, data = run_cli(["get-section", "2020/174", "26"], pages)
    assert data["section"]["provision_status"] == "not_in_force", data
    code, data = run_cli(["changes", "2020/174", "--since", "2026-11-01"], pages)
    assert data["total"] == 0 and "marked revoked" in data["warnings"][0], data
    # An earlier version must not read as current law.
    pages = regulation_pages()
    code, data = run_cli(["get-section", "2020/174", "26", "--version", "2023-09-21"], pages)
    assert data["section"]["provision_status"] == "historical_version", data
    # A commencement clause that leaves provisions to an Order in Council.
    pages[REG + "latest.xml/"] = fixture("regulation-2020-174-latest.xml").replace(
        b"These regulations come into force on", b"These regulations come into force on a date set by Order in Council, not"
    )
    code, data = run_cli(["get-section", "2020/174", "26"], pages)
    assert data["section"]["provision_status"] == "commencement_unconfirmed", data
    assert "Order in Council" in data["act"]["commencement"]["text"], data


def act_xml(*provisions: tuple[str, str, str], assent: str = "2026-12-01") -> ET.Element:
    body = "".join(f"<prov><label>{label}</label><heading>{heading}</heading><prov.body><para><text>{text}</text></para></prov.body></prov>"
                   for label, heading, text in provisions)
    return ET.fromstring(f'<act date.assent="{assent}"><body>{body}</body></act>')


def status_of(root: ET.Element, label: str = "10", today: dt.date = dt.date(2026, 12, 22)) -> str:
    cli = load_cli()
    info = cli.commencement_info(root, today)
    whole = {"legal_status": "in_force", "is_latest_version": True}
    status, reason = cli.provision_status(cli.find_section(root, label), root, instrument=whole, commencement=info)
    assert status != "commencement_unconfirmed" or info is None or "commencement" in reason or "own words" in reason, reason
    return status


ROYAL = "the date of Royal assent"
UNSETTLED = [
    f"This Act comes into force on the day after Royal assent, except that section 10 comes into force 6 months after {ROYAL}.",
    f"(1) Section 10 comes into force 6 months after {ROYAL}. (2) The rest of this Act comes into force on the day after {ROYAL}.",
    f"1 Section 10 comes into force on the day that is 28 days after {ROYAL}. 2 The rest of this Act comes into force on the day after {ROYAL}.",
    f"This Act comes into force 1 month after {ROYAL}.",
    f"Section 5 comes into force on 2 December 2026, and section 10 comes into force 6 months after {ROYAL}. The rest of this Act comes into force on 2 December 2026.",
    "This Act comes into force on 2 December 2026. However, section 10 does not come into force until 1 July 2027.",
    "The provisions of this Act, other than Part 2, come into force on 2 December 2026.",
    "This Act (except the last Part) comes into force on 2 December 2026.",
    "This Act comes into force on 31 February 2026.",
    f"This Act comes into force on the day after {ROYAL}, except section 10, which comes into force six months later.",
    "This Act, except section 10, comes into force on 2 December 2026.",
    "This Act (except section 10) comes into force on 2 December 2026.",
    "This Act (other than section 10) comes into force on 2 December 2026.",
    "Subject to subsection (2), this Act comes into force on 2 December 2026.",
    "Subject to section 12, this Act comes into force on 2 December 2026.",
    "The rest of this Act comes into force on 2 December 2026.",
    "Part 1 comes into force on 2 December 2026.",
    "This Part comes into force on 2 December 2026.",
    "This Act comes into force on 2 December 2026. Section 10 comes into force on 1 March 2027.",
    "This Act comes into force on 2 December 2026. Section 10 applies on and after 1 March 2027.",
    "This Act comes into force on the earlier of 1 March 2027 and a date set by Order in Council.",
    "This Act comes into force on a date appointed by the Governor-General.",
    "This Act comes into force on 2 December 2026 if the Minister gives notice.",
    "This Act comes into force on 2 December 2026: section 10 on a later date.",
    "Section 10 commences when the Minister says so. The rest of this Act comes into force on 2 December 2026.",
    "Section 10 takes effect at the start of the next financial year. The rest of this Act comes into force on 2 December 2026.",
    "Sections 4 to 12 come into force at the close of the first election after 2025. The rest of this Act comes into force on 2 December 2026.",
]
SETTLED = [
    f"This Act comes into force on the day after {ROYAL}.",
    "This Act comes into force on the day after the date on which it receives the Royal assent.",
    f"Section 10 comes into force 2 weeks after {ROYAL}. The rest of this Act comes into force on the day after {ROYAL}.",
    "(1) The following provisions come into force on 2 December 2026: (a) section 4: (b) sections 5 and 10(2): "
    "(2) The rest of this Act comes into force on 3 December 2026.",
    f"1 Sections 5 , 6 , and 7 , subparts 1 to 3 of Part 6, and Schedules 10 and 11 come into force on the day after {ROYAL}. 2 The rest of this Act comes into force on 3 December 2026.",
    "Section 10 comes into force on 2 December 2026, and the rest of this Act comes into force on 3 December 2026.",
    "Except as provided in subsection (2), this Act comes into force on 2 December 2026. (2) Section 10 comes into force on 3 December 2026.",
    "This Act may be cited as the Example Act 1962, and shall come into force on the 1st day of April 1962.",
    "These regulations come into force on the 28th day after the date of their notification in the Gazette.",
]


def check_only_a_settled_start_is_in_force() -> None:
    for heading in ("Commencement", "Short title and commencement", "Short Title"):
        for text in UNSETTLED:
            got = status_of(act_xml(("2", heading, text), ("10", "Duty", "A person must comply.")))
            assert got == "commencement_unconfirmed", f"{heading}: {text}: {got}"
        for text in SETTLED:
            got = status_of(act_xml(("2", heading, text), ("10", "Duty", "A person must comply.")))
            assert got == "in_force", f"{heading}: {text}: {got}"
    # A start stated outside the opening clauses, or by the provision itself.
    start, filler = ("2", "Commencement", SETTLED[0]), [(str(n), "Duty", "A person must comply.") for n in range(3, 10)]
    late = ("20", "Commencement of Part 3", "Part 3 comes into force 1 year after the date of Royal assent.")
    assert status_of(act_xml(start, *filler, ("10", "Duty", "A person must comply."), late)) == "commencement_unconfirmed"
    for heading in ("When Part 3 starts", "Application"):
        elsewhere = ("20", heading, "Part 3 comes into force on 1 July 2027.")
        assert status_of(act_xml(start, *filler, ("10", "Duty", "A person must comply."), elsewhere)) == "commencement_unconfirmed", heading
    own = ("10", "Duty", "A person must comply. This section comes into force on 1 July 2027.")
    assert status_of(act_xml(start, *filler, own)) == "commencement_unconfirmed"
    assert status_of(act_xml(start, *filler, own), "9") == "in_force"
    # Referring to a start is not setting one, and an instrument with no clause starts all at once.
    refers = ("10", "Transitional", "This section applies to a claim made before this Act comes into force.")
    assert status_of(act_xml(start, *filler, refers)) == "in_force"
    assert status_of(act_xml(("1", "Title", "This Act is the Example Act 2026."), *filler, refers)) == "in_force"
    # Without a readable assent date a counted start cannot be worked out.
    staged = act_xml(("2", "Commencement", SETTLED[2]), ("10", "Duty", "A person must comply."), assent="nulldate")
    assert status_of(staged) == "commencement_unconfirmed"


def check_end_of_day_commencement() -> None:
    for phrase in ("on the close of", "at the close of"):
        root = act_xml(
            ("2", "Commencement", f"This Act comes into force on 21 December 2026, except that section 10 comes into force {phrase} 22 December 2026."),
            ("10", "Duty", "A person must comply."),
        )
        for day in (21, 22):
            assert status_of(root, today=dt.date(2026, 12, day)) == "commencement_unconfirmed", (phrase, day)
        assert status_of(root, today=dt.date(2026, 12, 23)) == "in_force", phrase


def check_unsettled_start_is_shown_with_its_text() -> None:
    pages = regulation_pages()
    pages[REG + "latest.xml/"] = fixture("regulation-2020-174-latest.xml")
    pages[REG + "latest.xml/"] = re.sub(rb"come into force on <insertwords>.*?</insertwords>", b"come into force 6 months after a review", pages[REG + "latest.xml/"])
    code, data = run_cli(["get-section", "2020/174", "26"], pages)
    assert code == 0 and data["section"]["provision_status"] == "commencement_unconfirmed", data
    assert data["act"]["commencement"]["settled"] is False, data
    assert "6 months after a review" in data["act"]["commencement"]["text"], data


def check_changes_since_date() -> None:
    code, data = run_cli(["changes", "2020/174", "--since", "2024-06-01", "--text"], regulation_pages())
    assert code == 0 and (data["from_version"], data["to_version"]) == ("2023-09-21", "2026-10-08"), data
    by_label = {row["label"]: row for row in data["changes"]}
    assert by_label["26A"]["change"] == "repealed" and by_label["26"]["change"] == "text_changed", data["changes"]
    assert "2" not in by_label, "an unchanged clause was reported"
    assert by_label["26A"]["before_text"] and by_label["26A"]["after_text"], by_label["26A"]
    code, data = run_cli(["changes", "2020/174", "--since", "2026-11-01"], regulation_pages())
    assert code == 0 and data["total"] == 0 and data["from_version"] == data["to_version"], data
    # Older versions on a page this skill does not read: refuse, do not compare from the wrong text.
    pages = regulation_pages()
    pages[REG + "latest/versions/"] += b'<a rel="next" class="page-link" href="?page=2">Next</a>'
    code, data = run_cli(["changes", "2020/174", "--since", "2021-01-01"], pages)
    assert code == 1 and data["error"] == "history_not_covered", data
    code, data = run_cli(["changes", "2020/174", "--since", "last week"], regulation_pages())
    assert code == 1 and data["error"] == "bad_input", data


def check_agency_published_rules() -> None:
    path = "/secondary-legislation/agency-drafted/~2025/~273369/en/latest/"
    url = "https://www.legislation.govt.nz" + path
    code, data = run_cli(["get-act", url], {path: fixture("agency-published.html")})
    act = data.get("act", {})
    assert code == 0 and act["title"] == "Code of Welfare: Sheep and Beef Cattle", data
    assert act["text_available"] is False and act["listed_status"] == "in_force" and act["as_at"] is None, act
    assert act["agency_links"][0]["url"].split("/")[4].startswith("46051-Code-of-Welfare"), act
    code, data = run_cli(["get-section", url, "1"], {path: fixture("agency-published.html")})
    assert code == 1 and data["error"] == "text_not_held", data


CHECKS = [
    check_all_sections_unique_labels,
    check_heading_only_schedule_provisions_no_parent_label,
    check_regulation_search_returns_results,
    check_search_drift_is_not_an_empty_success,
    check_regulation_by_number_with_status,
    check_status_is_never_guessed,
    check_only_a_settled_start_is_in_force,
    check_end_of_day_commencement,
    check_unsettled_start_is_shown_with_its_text,
    check_changes_since_date,
    check_agency_published_rules,
]

if __name__ == "__main__":
    code = run_contract_test(SKILL_DIR)
    if code != 0:
        raise SystemExit(code)
    failed = 0
    for case in CHECKS:
        try:
            case()
            print(f"[PASS] contract {case.__name__.removeprefix('check_').replace('_', ' ')}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"[FAIL] contract {case.__name__}: {type(exc).__name__}: {str(exc)[:300]}")
    raise SystemExit(1 if failed else 0)
