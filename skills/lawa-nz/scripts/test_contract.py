#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("lawa_nz_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_card_parser_multi_p_and_state_reset() -> None:
    cli = _load_cli()
    single = cli.CardParser()
    single.feed(
        '<a href="/swim/beach-1"><h6>Beach One</h6><p>Wellington</p><p>Extra note</p>'
        '<span class="grade-icon--label">Good</span></a>'
    )
    assert single.in_p is False, "in_p stayed True after second </p> and </a>"
    assert single.cards[0]["subtitle"] == "Wellington"
    assert single.cards[0]["grade"] == "Good"

    parser = cli.CardParser()
    parser.feed(
        '<a href="/swim/beach-1"><h6>Beach One</h6><p>Wellington</p><p>Extra note</p>'
        '<span class="grade-icon--label">Good</span></a>'
        '<a href="/swim/beach-2"><h6>Beach Two</h6><p>Auckland</p>'
        '<span class="grade-icon--label">Caution</span></a>'
    )
    assert len(parser.cards) == 2
    assert parser.in_p is False and parser.in_h is False and parser.in_grade is False
    assert parser.cards[0]["subtitle"] == "Wellington"
    assert parser.cards[0]["grade"] == "Good", f"multi-p leaked into grade: {parser.cards[0]}"
    assert parser.cards[1]["title"] == "Beach Two", f"state bled into card 2: {parser.cards[1]}"
    assert parser.cards[1]["subtitle"] == "Auckland", f"state bled into card 2: {parser.cards[1]}"
    assert parser.cards[1]["grade"] == "Caution", f"state bled into card 2: {parser.cards[1]}"

    # Unclosed tag inside first card must reset on </a>
    p2 = cli.CardParser()
    p2.feed('<a href="/swim/a"><h6>Card A</h6><p>Unclosed</a><a href="/swim/b"><h6>Card B</h6><p>Clean</p></a>')
    assert len(p2.cards) == 2
    assert p2.cards[1]["title"] == "Card B", f"unclosed tag bled across </a>: {p2.cards[1]}"
    assert p2.cards[1]["subtitle"] == "Clean", f"unclosed tag bled across </a>: {p2.cards[1]}"


def test_commands_fail_closed_on_unexpected_json_shapes() -> None:
    cli = _load_cli()
    with mock.patch.object(cli, "get", return_value=({"error": "bad"}, "https://www.lawa.org.nz/x")):
        try:
            cli.cmd_river(SimpleNamespace(query=None, limit=5, json=True))
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for bad river payload, got {exc.code}"
        else:
            raise AssertionError("cmd_river failed open on dict payload")

    for bad in (None, [], {"TotalResultCount": 0}, {"ResultList": [123]}):
        with mock.patch.object(cli, "get", return_value=(bad, "https://www.lawa.org.nz/x")):
            try:
                cli.cmd_swim(SimpleNamespace(query=None, limit=5, json=True))
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for bad swim payload {bad!r}, got {exc.code}"
            else:
                raise AssertionError(f"cmd_swim failed open on {bad!r}")

    with mock.patch.object(cli, "get", side_effect=[({"bad": 1}, "u1"), ([], "u2")]):
        try:
            cli.cmd_ind(SimpleNamespace(lawa_id=None, parameter=None, limit=5, json=True))
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for bad indicator payload, got {exc.code}"
        else:
            raise AssertionError("cmd_ind failed open on dict payload")


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_card_parser_multi_p_and_state_reset()
    test_commands_fail_closed_on_unexpected_json_shapes()
    print("[PASS] contract lawa-nz CardParser state reset and schema fail-closed")
    raise SystemExit(0)
