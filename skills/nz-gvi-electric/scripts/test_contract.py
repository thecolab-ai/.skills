#!/usr/bin/env python3
"""Exercise the catalogue against trimmed markup with illustrative records."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")


def run(code, *opts, page=PAGE, error=None):
    with patch.object(cli, "fetch_text", return_value=page, side_effect=error), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*opts, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    p = run(0)
    a, b = p["results"]
    assert a["title"] == "2020 Demo One" and a["kilometres"] == 3600 and a["badges"] == ["arriving"]
    assert run(0, "--query", "leather")["results"] == [a]
    assert a["heading"] == "2020 Demo One Leather" and a["title"] == "2020 Demo One"
    assert a["on_road_costs"] == "+ ORC" and b["price_display"] == "$20,000" and b["kilometres"] == 1
    assert b["specifications"] == "Automatic, Hybrid, 1500cc"
    assert a["fuel"] == "Electric" and a["saving_display"] is None
    assert b["fuel"] == "Hybrid" and b["saving_display"] == "Save $500"
    assert run(0, "--arriving", "--fuel", "Electric")["results"] == [a]
    formatted = PAGE.replace("Demo One Leather", "“Dēmo–One” Leather")
    assert run(0, "--query", "Demo One", page=formatted)["results"][0]["heading"] == "2020 “Dēmo–One” Leather"
    assert run(0, "--sale", "--fuel", "hybrid")["results"] == [b]
    run(2, "--arriving", "--sale")
    run(2, "--fuel", "other")
    with patch.object(cli, "fetch_text", return_value=PAGE), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--sale"]) == 0
    assert "Dealer offer • Save $500" in out.getvalue()
    # Two prices and two titles for one listing number cannot verify either card.
    run(6, page=PAGE.replace("/22?", "/11?"))
    card = PAGE[PAGE.index("<li "):PAGE.index("</li>") + 5]
    extra = PAGE.replace("2 of 2", "3 of 3").replace("</ul>", card.replace("19,000", "18,000") + "</ul>")
    repeated = run(0, page=extra)
    assert repeated["results"] == [b] and repeated["meta"]["skipped_count"] == 2
    assert [s["position"] for s in repeated["meta"]["skipped"]] == [1, 3]
    missing = PAGE.replace("Auto, Electric", "Auto")
    assert run(0, page=missing)["results"][0]["fuel"] is None
    run(6, "--fuel", "electric", page=missing)
    assert run(0, "--fuel", "hybrid", page=missing)["meta"]["skipped_count"] == 1
    assert run(0, "--sale")["results"] == [b] and run(0, "--query", "oNE")["results"] == [a]
    assert run(0, "--limit", "1")["meta"]["truncated"]
    for args in (("--query", "absent"), ("--query", " "), ("--limit", "0"), ("--query", "one", "--sale")):
        run(2, *args)
    for old, new in (("19,000", "19,00"), ("3,600km", "3,600mi"), ("arriving", "sold"),
                     ("+ ORC", ""), ("One", "&#xFFFD;"), ("example", "�"),
                     ("/vehicle/example-one/11?s=1", "/vehicle/changed-name/62999?s=2"), ("/vehicle/", "/else/")):
        damaged = PAGE.replace(old, new, 1)
        p = run(0, page=damaged)
        assert p["results"] == [b] and p["meta"]["partial"]
        assert p["meta"]["skipped_count"] == 1 and p["meta"]["skipped"][0]["position"] == 1
        run(6, "--query", "one", page=damaged)
    first = PAGE.replace("of 2", "of 4").replace("</ul>", '</ul><a class="btn-next">></a>')
    last = PAGE.replace("1 to 2 of 2", "3 to 4 of 4").replace('current">1', 'current">2')
    other = last.replace("/11?", "/31?").replace("/22?", "/32?")
    meta = run(0, error=[first, other])["meta"]
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 4
    assert meta["source_pages"] == [cli.URL, cli.URL + "?Page=2"]
    for pages in ([first, first], [first, last], [first.replace("of 4", "of 5"), other]):
        run(6, error=pages)
    for page in ("", PAGE[:-12], PAGE.replace("of 2", "of 3"), PAGE.replace("km", "miles")):
        run(6, page=page)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=[first, cli.nzfetch.FetchError("timeout")])
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"


def check_empty():
    blank = (ROOT / "tests/fixtures/empty.html").read_text()
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "fetch_text", side_effect=[blank]), redirect_stdout(out):
            assert cli.main(flags) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no vehicles listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            blank.encode(), "text/html", cli.URL + "?Text=zzqxwv89137")):
        assert cli.lookup([])["error"]["code"] == 6
    run(6, page=blank.replace("<h2>", '<a class="search-type active">Leaf</a><h2>'))
    run(6, page="<html><!--" + PAGE + "--></html>")
    run(6, page=blank.replace("Your search returned no results.", "Maintenance"))
    for body in (blank, PAGE):
        run(6, page=body.replace("</html>", "<h1>Internal server error</h1></html>"))
    run(6, page=blank.replace("</html>", PAGE))
    first = PAGE.replace("of 2", "of 4").replace("</ul>", '</ul><a class="btn-next">></a>')
    run(6, error=[first, blank])
    run(6, page=blank.replace("</html>", "<a rel='next'>Next</a></html>"))


def check_redirects():
    first = PAGE.replace("of 2", "of 4").replace("</ul>", '</ul><a class="btn-next">></a>')
    last = PAGE.replace("1 to 2 of 2", "3 to 4 of 4").replace('current">1', 'current">2')
    last = last.replace("/11?", "/31?").replace("/22?", "/32?")
    for final in (cli.URL, cli.URL + "?Page=3", cli.URL + "/?Page=2"):
        replies = [(first.encode(), "text/html", cli.URL), (last.encode(), "text/html", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            result = cli.lookup([])
        if final.endswith("Page=2"):
            assert result["meta"]["returned"] == 4
        else:
            assert result["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
