#!/usr/bin/env python3
"""Replay match cards with conflicting or missing fields."""
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixture
from contract_test import run_contract_test


def run(*args, page=PAGE, code=0):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"].startswith(cli.PAGE)
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def check():
    fixture()
    assert run("1")["meta"]["total"] == 2
    exact = run("1", "--club", "lions", "--round", "round 7")
    assert exact["results"][0]["result"] == "Match drawn" and exact["meta"]["returned"] == 1
    assert not exact["meta"]["partial"] and exact["meta"]["grand_final_listed"]
    for args in (("2022",), ("12",), ("1", "--page", "2"), ("1", "--club", "Unknown"),
                 ("1", "--round", " "), ("1", "--club", "Hawks"), ("1", "--round", "Round 2")):
        run(*args, code=2)
    for old, new in (("2017", "2018"), ("round_number", "unknown"), ("</html>", ""),
                     ("<html>", '<a rel="next">'), ("<html>", '<html><!--><a href="/two">Next</a><!-- -->'),
                     ("<html>", '<html><a href="/two"><span>Next</span></a>'), ("/matches/1", "/matches/2")):
        run("1", page=PAGE.replace(old, new), code=6)
    for old, new in (("7.1", "7.2"), (">43<", ">0<"), ("Crows by 6", "Crows by 4"),
                     ('<div class="row">', '<div class="row" style="visibility:hidden">'),
                     ("Crows by 6", "Lions by 6"), ("home_team_score", "away_team_score"),
                     ("Adelaide Crows", "<s>Adelaide Crows</s>"), ("/matches/1", "/matches/3")):
        page = PAGE.replace(old, new, 1)
        result = run("1", page=page)
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and not m["grand_final_listed"]
        assert m["skipped"][0]["round"] == "Grand Final" and result["results"][0]["result"] == "Match drawn"
        run("1", "--club", "Crows", page=page, code=6)
    start = PAGE.index(cli.CARD)
    end = PAGE.index(cli.ROUND, start)
    for opening, closing in (("<div hidden>", "</div>"), ("<del>", "</del>")):
        page = PAGE[:start] + opening + PAGE[start:end] + closing + PAGE[end:]
        data = run("1", page=page)
        assert data["meta"]["partial"] and data["meta"]["returned"] == 1
        assert data["meta"]["skipped"][0]["round"] == "Grand Final"
        run("1", "--round", "Grand Final", page=page, code=6)
        hidden = opening + PAGE[start:end].replace("/matches/1", "/matches/42") + closing
        page = PAGE[:end] + hidden + PAGE[end:]
        data = run("1", page=page)
        assert data["meta"]["returned"] == 2 and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["position"] == 2
    assert run("1", page=PAGE.replace("Match drawn", "Lions by 0"))["meta"]["returned"] == 1
    assert run("1", page=PAGE.replace("Grand Final", "Semi Finals"))["meta"]["partial"]
    run("1", page=cli.nzfetch.Blocked("403"), code=4)
    run("1", page=cli.nzfetch.FetchError("down"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="8")
    assert run("1", page=limited, code=4)["error"]["retry_after"] == "8"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    check()
    raise SystemExit(run_contract_test(ROOT))
