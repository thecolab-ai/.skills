#!/usr/bin/env python3
"""Check the Mater draw results."""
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
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "draw.html").read_text()
    args = ("--game", "cars", "--draw", "21")
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, data = invoke(*args)
        assert not code and data["meta"]["main_result"] == "published"
        first, second = data["results"]
        assert first["winning_number"] == "01234" and first["date"] == "2000-04-20"
        assert second["winner_count"] == 5 and "winning_number" not in second
        assert invoke("--game", "unknown", "--draw", "1")[0] == invoke("--game", "home", "--draw", "0")[0] == 2
        assert invoke("--game", "home", "--draw", "21")[0] == 6
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("CFC21", "CFC 21")):
        code, data = invoke(*args)
        assert not code and data["meta"]["main_result"] == "published"
        assert data["results"][0]["prize"] == "CFC 21 Major Draw"
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("19 April", "21 April")):
        code, data = invoke(*args)
        assert not code and not data["meta"]["partial"]
        assert data["results"] == [first, dict(second, date="2000-04-21")]
        assert data["meta"]["latest_data"] == "2000-04-21"
        assert "after the draw date" in data["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("19 April 2000", "1 May 2999")):
        code, data = invoke(*args)
        assert not code and data["meta"]["partial"] and data["results"] == [first]
    for attr in ("hidden", 'aria-hidden="true"', 'style="display:none"'):
        marker = "<div " + cli.CARD
        hidden = f"<div {attr} " + cli.CARD
        before, bonus = page.split("<h2>Bonus")
        for changed, expected in ((page.replace(marker, hidden, 1), [second]),
                                  (before + "<h2>Bonus" + bonus.replace(marker, hidden), [first])):
            with patch.object(cli.nzfetch, "fetch_text", return_value=changed):
                code, data = invoke(*args)
                assert not code and data["meta"]["partial"] and data["results"] == expected
                assert data["meta"]["main_result"] == ("published" if first in expected else "unverified")
    for altered in (page.replace('<span title=', '<span style="text-decoration:line-through" title='),
                    page.replace('<span title=', '<del><span title=').replace("</span>\n</div>", "</span></del>\n</div>"),
                    page.replace("CFC21", "CFC 20")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=altered):
            code, data = invoke(*args)
            assert not code and data["meta"]["main_result"] == "unverified"
            assert data["meta"]["partial"] and data["results"] == [second]
    for field in ("PrizeTitle", "PrizeDate", "WinnersToggle"):
        for style in ('style="text-decoration:line-through"', 'hidden', 'style="display:none"'):
            before, bonus = page.split("<h2>Bonus")
            tag = f'class="x-{field}"'
            altered = before + "<h2>Bonus" + bonus.replace(tag, f"{tag} {style}", 1)
            with patch.object(cli.nzfetch, "fetch_text", return_value=altered):
                code, data = invoke(*args)
                assert not code and data["meta"]["skipped"] == ["bonus prize 1"]
                assert data["meta"]["partial"] and data["results"] == [first]
    bonuses = page[:page.index("<h2>Main")] + page[page.index("<h2>Bonus"):]
    with patch.object(cli.nzfetch, "fetch_text", return_value=bonuses.replace(">2</div>", ">1</div>")):
        code, data = invoke(*args)
        assert not code and data["meta"]["main_result"] == "not listed" and data["results"] == [second]
    for bad in ("", page[:-10], bonuses, page.replace("No. 21", "No. 5"),
                page.replace("<body>", '<body><a rel="next">Next</a>')):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert invoke(*args)[0] == 6
    for bad in (page.replace("CFC21", "CFC20"), page.replace("01234", "0", 1),
                page.replace("5 Winners", "? Winners"), page.replace("19 April", "31 April")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            code, data = invoke(*args)
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["returned"] == 1
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke(*args)
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: groups, counts, unknowns, partial results and access errors")
    code, data = invoke("--game", "cars", "--draw", "131")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["total"] == len(data["results"]) + m["skipped_count"]
    print(f"[PASS] live: {m['returned']} prizes, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
