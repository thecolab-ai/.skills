#!/usr/bin/env python3
"""Check the instant game directory and odds table."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    index = (FIXTURES / "list.html").read_text()
    game = (FIXTURES / "game.html").read_text()
    args = ("--game", "demo")
    with patch.object(cli.nzfetch, "fetch_text", return_value=index):
        code, data = invoke()
        assert not code and data["meta"]["total"] == 1
        assert data["results"][0]["listing_updated"] == "2000-01-02T03:04:05Z"
        assert invoke("--game", "unknown")[0] == invoke("--game", "../demo")[0] == 2
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, game]):
        code, data = invoke(*args)
        assert not code and not data["meta"]["partial"]
        result = data["results"][0]
        assert result["levels"][1]["odds_format_unclear"] and result["levels"][0]["odds"] == "1 in 2,000"
        assert "ended" in result["claims_and_end_notices"][0] and result["game_number"] == "123"
    for tag in ("del", "s", "strike"):
        withdrawn = game.replace("1 in 2,000", f"<{tag}>1 in 2,000</{tag}>")
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, withdrawn]):
            code, data = invoke(*args)
            assert not code and data["meta"]["partial"]
            assert data["meta"]["skipped"] == ["demo prize row 1"]
            assert data["results"][0]["levels"] == result["levels"][1:]
    corrected = game.replace("0 of 2", "<del>0 of 2</del><ins>1 of 2</ins>")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, corrected]):
        code, data = invoke(*args)
        assert not code and data["meta"]["partial"]
        assert data["results"][0]["claims_and_end_notices"] == result["claims_and_end_notices"][:1]
    tile = index[index.index("[0,{"):index.index("}]]") + 2]
    for value in ("demo", "Demo", "2000-01-02T03:04:05Z"):
        quoted = f"&quot;{value}&quot;"
        for bad in (quoted, f"[1,{quoted}]", f"[0,{quoted},0]"):
            damaged = tile.replace(f"[0,{quoted}]", bad)
            with patch.object(cli.nzfetch, "fetch_text", return_value=index.replace(tile, damaged)):
                assert invoke()[0] == 6
            mixed = index.replace(tile, damaged + "," + tile)
            with patch.object(cli.nzfetch, "fetch_text", return_value=mixed):
                code, data = invoke()
                assert not code and data["meta"]["skipped"] == ["listing 1"]
                assert [g["game"] for g in data["results"]] == ["demo"]
    compact = game.replace("1 in ", "1in ")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, compact]):
        code, data = invoke(*args)
        assert not code and not data["meta"]["partial"]
        assert data["results"][0]["overall_odds"] == "1in 181.82"
        assert data["results"][0]["overall_odds_format_unclear"]
        assert data["results"][0]["levels"][0]["odds"] == "1in 2,000"
    bare = game.replace("1 in 181.82", "181.82")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, bare]):
        code, data = invoke(*args)
        assert not code and not data["meta"]["partial"]
        assert data["results"][0] == dict(result, overall_odds="181.82", overall_odds_format_unclear=True)
    assert result["overall_odds"] == "1 in 181.82" and not result["overall_odds_format_unclear"]
    alternate = game.replace("Odds of Winning", "Odds of winning")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, alternate]):
        code, data = invoke(*args)
        assert not code and data["results"] == [result]
    blank = '<div class="grid grid-cols-4">' + '<span> </span>' * 4 + '</div>'
    padded = game.replace("<h2>Game Information", blank + "<h2>Game Information")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, padded]):
        code, data = invoke(*args)
        assert not code and not data["meta"]["partial"]
        assert data["results"] == [result] and result["prize_rows"] == 2
    for changed in (game.replace("<p>This game", "<div>This game").replace("2000.</p>", "2000.</div>"),
                    game.replace("2000.</p>", "2000.</p><hr>")):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, changed]):
            code, data = invoke(*args)
            assert not code and data["results"][0]["claims_and_end_notices"] == result["claims_and_end_notices"]
    for bad in ("", index[:-10], index.replace("<html>", '<a rel="next">Next</a>'),
                index.replace("initialTiles", "results")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    for bad in (game.replace("Prize levels", "Other"), game.replace("/demo", "/another"),
                game.replace("Overall odds:", "Old odds:"), game.replace("181.82", "unknown"),
                game.replace("1 in 181.82", "181.8.2"),
                game.replace("1 in 181.82", "<del>1 in 4.25</del> <ins>1 in 5.25</ins>"),
                game.replace("1 in 181.82", "<del>1 in 4.25</del>"),
                game.replace("1 in 181.82", "1 in 4.25 to 1 in 5.25"),
                game.replace("1 in 181.82", "4.25 5.25")):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, bad]):
            assert invoke(*args)[0] == 6
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, game.replace("$50", "unknown")]):
        code, data = invoke(*args)
        assert not code and data["meta"]["partial"] and data["meta"]["skipped"] == ["demo prize row 1"]
        assert len(data["results"][0]["levels"]) == 1
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[index, exc]):
            code, data = invoke(*args)
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: game list, prize table, unknown odds format and errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["total"] == len(data["results"]) + m["skipped_count"]
    print(f"[PASS] live: {m['total']} games, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
