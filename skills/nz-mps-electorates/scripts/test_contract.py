#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-mps-electorates."""
import contextlib
import io
import json
import re
import sys
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402

# Trimmed real rows; the rest of the 71 electorates and the list are padded with made-up members.
REAL = (SKILL_DIR / "tests/fixtures/successful-candidates.html").read_text(encoding="utf-8")


def page(electorates=71, members=130):
    real_seats = len(re.findall(r" Electorate\s*</a>", REAL))
    rows = "".join(f"<tr><td><div>PADDING{n}, Sam</div></td><td>Seat {n} Electorate</td></tr>" for n in range(electorates - real_seats))
    rows += "".join(f"<tr><td><div>LISTER{n}, Kim</div></td><td>List Seat</td></tr>" for n in range(members - electorates - REAL.count("List Seat")))
    return REAL.replace("</tbody>", f"<tr><td><h3>Padding Party</h3></td><td></td></tr>{rows}</tbody>")


def run(argv, answer):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=answer if isinstance(answer, BaseException) else None, return_value=answer), \
            mock.patch.object(sys, "argv", ["cli.py", *argv, "--json"]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main()
    return code, json.loads(out.getvalue() or "{}"), json.loads(err.getvalue() or "{}")


def test_members_are_labelled_as_elected():
    code, payload, err = run(["list"], page())
    assert code == 0, err
    assert payload["total"] == 130 and payload["complete"] is True and len(payload["data"]) == 130
    assert {row["record_status"] for row in payload["data"]} == {"as elected"}
    assert "as elected on 7 November 2026" in payload["warnings"][0] and "updated on 8 December" in payload["source"]["freshness"]
    code, payload, _ = run(["list", "--limit", "5"], page())
    assert payload["complete"] is False and payload["warnings"][0].startswith("Showing 5 of 130")


def test_lookups():
    for argv, name, electorate in (
        (["mp", "Chloe Swarbrick"], "SWARBRICK, Chlöe", "Auckland Central"), (["mp", "Swarbrick, Chlöe"], "SWARBRICK, Chlöe", "Auckland Central"),
        (["electorate", "epsom"], "SEYMOUR, David", "Epsom"), (["party", "greens"], "ABEL, Steve", "List"), (["party", "act"], "CHHOUR, Karen", "List"),
    ):
        code, payload, err = run(argv, page())
        assert code == 0 and (payload["data"][0]["name"], payload["data"][0]["electorate"]) == (name, electorate), (argv, payload, err)
    row = run(["mp", "David Seymour"], page())[1]["data"][0]
    assert row["official_parliament_emails"] is None and row["current_roles"] is None and row["member_type"] == "electorate"
    for name in ("Hon David Seymour", "David Seymour MP", "Rt. Hon. David Seymour"):
        assert run(["mp", name], page())[1]["data"][0]["name"] == row["name"], name
    code, payload, _ = run(["mp", "Nobody Atall"], page())
    assert code == 0 and payload["data"] == [] and any("does not mean" in note for note in payload["warnings"])
    for argv in (["party", "Whigs"], ["electorate", "Atlantis"], ["electorate", " "], ["list", "--limit", "0"]):
        assert run(argv, page())[0] == 2, argv


def test_committee_and_portfolio_are_unavailable_without_a_request():
    for command, hint in (("committee", "bot wall"), ("portfolio", "nz-ministers")):
        code, payload, err = run([command, "health"], AssertionError("must not fetch"))
        assert code == 7 and not payload and err["error"] == "unavailable" and hint in err["message"], (command, err)


def test_incomplete_changed_or_blocked_pages_fail():
    fetch = cli.nzfetch
    for name, answer, code, error in (
        ("electorate missing", page(electorates=70), 6, "source_schema_failure"),
        ("list cut short", page(members=100), 6, "source_schema_failure"),
        ("not official", page().replace("Official Result", "Preliminary Count"), 6, "source_schema_failure"),
        ("columns changed", page().replace("<th>Seat</th>", "<th>Votes</th>"), 6, "source_schema_failure"),
        ("cut off", page()[:3000], 6, "source_schema_failure"),
        ("challenge", "<title>Just a moment...</title>", 4, "blocked"),
        ("refused", fetch.Blocked("HTTP 403; configure FETCH_PROXY"), 4, "blocked"),
        ("down", fetch.FetchError("timed out"), 5, "source_unavailable"),
    ):
        got, payload, err = run(["list"], answer)
        assert (got, err.get("error")) == (code, error) and not payload, (name, got, err)
        assert "PROXY" not in err["message"], err


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(f"[PASS] {name}", file=sys.stderr)
    raise SystemExit(run_contract_test(SKILL_DIR))
