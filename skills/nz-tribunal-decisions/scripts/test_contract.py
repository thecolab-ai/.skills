#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for this skill."""
import contextlib
import io
import json
import re
import sys
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402

import cli  # noqa: E402

LISTING = (FIXTURES / "human-rights.html").read_text(encoding="utf-8")
NO_RESULTS = (FIXTURES / "no-results.html").read_text(encoding="utf-8")


def run(argv, pages):
    """Run the CLI against page text, in order; the last page repeats."""
    queue, seen, out = list(pages), [], io.StringIO()

    def fake_fetch(url, **_):
        seen.append(url)
        page = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(page, Exception):
            raise page
        return page

    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] and payload["meta"]["publisher"] and payload["meta"]["retrieved_at"].endswith("Z")
    assert isinstance(payload["results"], list)
    assert ("error" in payload) == (code != 0) and (code == 0 or payload["error"]["code"] == code), payload
    return code, payload, seen


def check_latest():
    code, data, seen = run(["latest", "human-rights"], [LISTING])
    assert code == 0 and [row["citation"] for row in data["results"]] == ["[2026] NZHRRT 45", "[2026] NZHRRT 44"], data
    assert data["meta"]["latest_data"] == "2026-12-11" and data["meta"]["complete"] is True, data["meta"]
    assert any("another body's citation" in note for note in data["meta"]["notes"]), data["meta"]
    assert data["results"][0]["title"].endswith("NZHRRT 45"), "file type and size must not be part of the title"
    assert not any("/assets/" in url for url in seen), "PDFs must never be fetched"


def check_subject_search_and_no_name_search():
    code, data, _ = run(["search", "privacy act", "--body", "human-rights"], [LISTING])
    assert code == 0 and [row["citation"] for row in data["results"]] == ["[2026] NZHRRT 45"], data
    assert data["meta"]["left_out"] == {"no_subject_match": 1, "other_body": 1}, data["meta"]
    for query, found in (("strike out", 1), ("NZHRRT 45", 1), ("hospital", 1)):
        code, data, _ = run(["search", query, "--body", "human-rights"], [LISTING])
        assert code == 0 and len(data["results"]) == found, (query, data)
    for name in ("Rata", "Rimu", "Kauri", "Rata Privacy", "Zzyzx"):
        code, data, _ = run(["search", name, "--body", "human-rights"], [LISTING])
        assert code == 7 and data["results"] == [] and name not in data["error"]["message"], (name, data)
    # Across all bodies, a person who only appears in a withheld body must not be confirmed by a count.
    code, data, _ = run(["search", "Rata"], [LISTING.replace("NZHRRT", "NZPSPLA").replace("NZREADT", "NZPSPLA")])
    assert code == 7 and "site_total" not in data["meta"], data
    row = {"title": "[2026] NZEmpC 1 A v B", "summary": "(Judgment of Judge Totara, 1 May 2026) STAY", "pdf_url": ""}
    assert cli.is_subject_match(row, "stay") and not cli.is_subject_match(row, "Totara")


def check_all_bodies_search_skips_what_it_cannot_place():
    page = LISTING.replace("[2026] NZHRRT 44", "[2026] NZTT Wellington 44").replace("Human Rights Act 1993", "Privacy Act 2020")
    code, data, seen = run(["search", "Privacy Act"], [page])
    assert code == 0 and [row["body"] for row in data["results"]] == ["human-rights"], data
    # An empty filter plus a year makes the live site claim "no results".
    _, _, seen = run(["search", "Privacy Act", "--year", "2026"], [page])
    assert seen == ["https://www.justice.govt.nz/courts/decisions/?Keywords=Privacy+Act&Year=2026"], seen


def check_named_individuals_are_withheld():
    page = LISTING.replace("NZHRRT", "NZPSPLA")
    code, data, _ = run(["latest", "private-security"], [page])
    row = data["results"][0]
    assert code == 0 and row["title"] is None and row["summary"] is None and row["names_withheld"] is True, row
    assert "Rata" not in json.dumps(data["results"]), data["results"]
    code, data, seen = run(["search", "firearm", "--body", "coroners"], [LISTING])
    assert code == 7 and not seen, "text search must be refused before any request"


def check_paging_and_partial_reads():
    page = lambda n: re.sub(r"NZHRRT[ -]4", f"NZHRRT 9{n}", LISTING).replace("<span>3</span> items", "<span>400</span> items")  # noqa: E731
    code, data, seen = run(["latest", "human-rights", "--limit", "8"], [page(1), page(2), page(3), page(4)])
    # Fixture links repeat across pages, so de-duplication also has to hold.
    assert code == 0 and "start=25" in seen[1] and len(seen) <= cli.MAX_PAGES, seen
    assert data["meta"]["complete"] is False and "400 matches" in data["meta"]["notes"][0], data["meta"]
    assert cli.out_of_order(["2015-01-01", "2026-01-01"]) and not cli.out_of_order(["2026-12-10", "2026-12-18", "2026-11-01"])


def check_empty_drift_and_blocks():
    code, data, _ = run(["search", "zzqxxq"], [NO_RESULTS])
    assert code == 0 and data["results"] == [] and data["meta"]["site_total"] == 0 and data["meta"]["complete"] is True, data
    for broken in ("<html><body>New design</body></html>", LISTING.replace("<article", "<section"), LISTING.replace("<header>", "<div>")):
        code, data, _ = run(["search", "privacy"], [broken])
        assert code == 6 and data["error"]["type"] == "schema_failure", data
    code, data, _ = run(["latest", "human-rights"], [cli.nzfetch.FetchError("HTTP 405 from https://www.justice.govt.nz/")])
    assert code == 4 and data["error"]["type"] == "blocked", data
    for argv in (["latest", "tenancy"], ["latest", "human-rights", "--year", "1901"], ["latest", "human-rights", "--limit", "0"], ["search", "--", "?!"]):
        code = cli_code(argv)
        assert code == 2, (argv, code)


def cli_code(argv):
    with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(cli.nzfetch, "fetch_text", side_effect=AssertionError("no request expected")):
        return cli.main(argv)


def check_dates_and_bodies():
    for title, summary, expected in (
        ("Manning (2026) 11 Te Waipounamu MB 185", "16.12.2026 | Judge | Section 280", "2026-12-16"),
        ("LWM v NHC CEIT-2025-0007 [16-Sep-2026].pdf", "Costs", "2026-09-16"),
        ("[2026] NZEmpC 1", "(Interlocutory Judgment of Judge X, 18 December 2026) STAY", "2026-12-18"),
        ("X TRI-2021-100-002", "Decision date: 16 May 2024. Appeal dismissed on 30 June 2025.", "2024-05-16"),
        ("[2018] NZACA 3", "Appeal dismissed on 30 June 2025.", None),
    ):
        assert cli.decision_date(title, summary) == expected, (title, summary)
    assert len(cli.BODIES) == 27 and not any("Tenancy" in body.name for body in cli.BODIES.values())
    assert cli.body_of({"title": "A v B [2026] Māori Appellate Court MB 656 (2026 APPEAL 656)"}) == "maori-appellate-court"
    assert cli.body_of({"title": "A v B (2026) 11 Te Waipounamu MB 185 (11 TWP 185)"}) == "maori-land-court"


def main() -> int:
    result = audit_skill(SKILL_DIR)
    if result["ok"]:
        for name, check in sorted(globals().items()):
            if name.startswith("check_"):
                check()
                result["checks"].append(name.removeprefix("check_"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
