#!/usr/bin/env python3
"""Offline HDC index checks."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
BODY = (SKILL / "tests/fixtures/index.html").read_text(encoding="utf-8")
ARGS = ["2026", "--occupation", "Midwife", "--right", "4(1)", "--page", "2"]


def read(body=BODY, args=ARGS):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[body]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        return cli.run([*args, "--json"])


def fixtures():
    out = read()
    row, = out["results"]
    assert row["listed_date"] == "2026-09-03" and row["title"] == "Example & test"
    assert row["providers"] is None and row["rights"] == ["4(1)", "4(2)"]
    info = out["meta"]
    assert "filter-rights=4-1&page=2" in info["source_url"]
    assert info["filters"]["occupations"] == "Midwife"
    assert info["total"] == 13 and info["partial"] and info["paging_complete"]
    assert info["latest_data"] == row["listed_date"] and info["next_page"] is None


def later_publication():
    body = BODY.replace("2026", "2024").replace("03 Sept 2024", "21 Jan 2025")
    out = read(body, ["2024", *ARGS[1:]])
    assert out["results"] and out["results"][0]["listed_date"] == "2025-01-21"
    assert out["meta"]["filters"]["year"] == "2024"
    assert out["meta"]["latest_data"] == "2025-01-21"


def missing_page():
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert read(missing, ["2026", "--page", "99"])["error"]["type"] == "invalid_input"
    assert read(missing, ["2026"])["error"]["type"] == "upstream_unavailable"
    missing.retry_after = "30"
    assert read(missing)["error"]["retry_after"] == "30"


def hostile():
    label = "Senior Medical Office (SMO)"
    body = BODY.replace("Midwife", label).replace("midwife", "senior-medical-office-smo")
    out = read(body, [*ARGS[:2], label, *ARGS[3:]])
    assert out["results"] and out["results"][0]["occupations"] == [label]
    assert "filter-occupations=senior-medical-office-smo" in out["meta"]["source_url"]
    start, end = BODY.index("<a "), BODY.index("</a>") + 4
    cards = "".join(BODY[start:end].replace("/example/", f"/example-{i}/") for i in range(12))
    first = (BODY[:start] + cards + BODY[end:]).replace("Page 2", "Page 1")
    meta = read(first, ARGS[:-2])["meta"]
    assert meta["next_page"] == 2 and not meta["paging_complete"] and meta["total"] is None
    mixed = read(first.replace("03 Sept", "31 Dec", 1), ARGS[:-2])
    assert len(mixed["results"]) == 11 and mixed["meta"]["partial"]
    assert mixed["meta"]["skipped"] == 1 and mixed["meta"]["skipped_cards"] == [1]
    duplicate = read(BODY[:end] + BODY[start:])
    assert len(duplicate["results"]) == 1 and duplicate["meta"]["skipped_cards"] == [2]
    assert duplicate["meta"]["partial"] and duplicate["meta"]["total"] is None
    empty = BODY[:BODY.index('<div class="c-pagination"')] + "</html>"
    assert "No match" in read(empty, ARGS[:-2])["error"]["message"]
    for bad in ("", BODY[:-10], BODY.replace("/example/", "/../bad/"), BODY.replace("Sept 2026", "Sept 2025"),
                BODY.replace("03 Sept", "31 Dec"), BODY.replace("2 of 2", "2 of 3"),
                BODY.replace("Rights", "Codes"), BODY.replace("4(1)</span>", "5</span>"),
                BODY.replace("Page 2", "Page 1", 1), BODY[:start] + BODY[end:]):
        result = read(bad)
        assert not result["results"] and result["error"]["code"] == 6
    for args in (["2027"], ["2026", "--page", "0"], [*ARGS, "--provider", "unknown"],
                 ["2026", "--right", "4???1"], ["2026", "--occupation", "wrong"]):
        assert read(args=args)["error"]["code"] == 2
    assert read(BODY.replace(" selected", ""))["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    later_publication()
    missing_page()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
