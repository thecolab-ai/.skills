#!/usr/bin/env python3
"""Check letter and entry attribution without live requests."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, CARD, fixture
from contract_test import audit_skill


def checks():
    for link in ('<a href="?page=2">2</a>', '<link rel="alternate next" href="/more">'):
        with patch.object(cli, "fetch_text", return_value=PAGE.replace("</html>", link + "</html>")):
            assert cli.lookup(["--letter", "C"])["error"]["code"] == 6
    fixture()
    args = ["--letter", "c"]
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for bad in ([], ["--letter", "AB"], ["--letter", "7"], args+["--item", " "]):
            assert cli.lookup(bad)["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.lookup(args+["--item", "ar"])["results"][0]["item"] == "Card"
        assert cli.lookup(args+["--item", "unknown"])["error"]["code"] == 2
        for bad in ("", PAGE[:-8], PAGE.replace("<h1>", "<h2>"), PAGE.replace("page=C", "page=B"),
                    PAGE.replace("items/c", "items/d"), PAGE.replace(CARD, CARD+CARD),
                    PAGE.replace("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = bad
            assert cli.lookup(args)["error"]["code"] == 6
        other = CARD.replace("Card", "Carton").replace("/card", "/carton")
        for a,b in (("First", "must &#xfffd; go"), ("First", "must &#65533; go"),
                    ("First", "<del>First</del>"), ("First", '<span hidden>First</span>'),
                    ("First line. <p>Second line.<p/>", ""), ("items/c", "items/a"),
                    ("spf-article-card--body", "new-body"),
                    ("<h2>Carton", "<h2>Can"), ("Read more...", "Other")):
            fetch.return_value = PAGE.replace(CARD, CARD + other.replace(a, b), 1)
            doc = cli.lookup(args)
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
            assert [r["item"] for r in doc["results"]] == ["Card"]
        for attr in ('hidden', 'aria-hidden="true"', 'style="DISPLAY: none !important"', 'class="d-none"'):
            wrapped = f"<div {attr}><section>{other}</section></div>"
            fetch.return_value = PAGE.replace(CARD, wrapped, 1)
            assert cli.lookup(args)["error"]["code"] == 6
            fetch.return_value = PAGE.replace(CARD, wrapped + CARD, 1)
            doc = cli.lookup(args)
            assert doc["meta"]["skipped_count"] == 1 and doc["results"][0]["item"] == "Card"
        fetch.return_value = PAGE.replace(CARD, CARD + '<div class="spf-article-card--body">orphan</div>', 1)
        assert cli.lookup(args)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        assert cli.lookup(args)["error"]["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(args)["error"]["code"] == 5


def check_cross_reference():
    combined = CARD.replace("Card", "Card and paper rolls").replace("items/c/card", "items/p/paper-rolls")
    with patch.object(cli, "fetch_text", return_value=PAGE.replace(CARD, CARD + combined, 1)) as fetch:
        doc = cli.lookup(["--letter", "C", "--item", "pāper–rolls"])
        assert doc["results"][0]["url"].endswith("items/p/paper-rolls")
        assert doc["meta"]["total"] == 2 and not doc["meta"]["partial"]
        for path in ("q/paper-rolls", "p/plastic", "p/../paper-rolls"):
            bad = combined.replace("p/paper-rolls", path)
            fetch.return_value = PAGE.replace(CARD, CARD + bad, 1)
            doc = cli.lookup(["--letter", "C"])
            assert [r["item"] for r in doc["results"]] == ["Card"]
            assert doc["meta"]["skipped_count"] == 1
            assert "Card and paper rolls" in doc["meta"]["skipped"][0]
            assert cli.lookup(["--letter", "C", "--item", "rolls"])["error"]["code"] == 6
        fetch.return_value = PAGE.replace(CARD, CARD + combined * 2, 1)
        doc = cli.lookup(["--letter", "C"])
        assert doc["meta"]["skipped_count"] == 2
        assert all("Card and paper rolls" in x for x in doc["meta"]["skipped"])


def check_hidden_heading():
    other = CARD.replace("Card", "Concealed").replace("/card", "/concealed")
    for attr in ('hidden', 'style="display:none"', 'aria-hidden="true"'):
        hidden = other.replace('<span class=', f'<span {attr} class=')
        with patch.object(cli, "fetch_text", return_value=PAGE.replace(CARD, CARD + hidden, 1)):
            doc = cli.lookup(["--letter", "C"])
            assert doc["meta"]["skipped_count"] == 1
            assert "Concealed" not in json.dumps(doc)


def check_plural():
    cases = CARD.replace("Card", "Carton boxes").replace("/card", "/carton-boxes")
    args = ["--letter", "C", "--item", "cārtōns"]
    with patch.object(cli, "fetch_text", return_value=PAGE.replace(CARD, cases)) as fetch:
        doc = cli.lookup(args)
        assert [r["item"] for r in doc["results"]] == ["Carton boxes"]
        assert doc["meta"]["returned"] == 1 and "final s" in doc["meta"]["scope"]
        assert cli.lookup([*args[:-1], "carts"])["error"]["code"] == 2
        fetch.return_value = PAGE.replace(CARD, cases + CARD.replace("Card", "Cartons"), 1)
        assert [r["item"] for r in cli.lookup(args)["results"]] == ["Cartons"]
        fetch.return_value = PAGE.replace(CARD, cases + CARD.replace("First", "<del>First</del>"), 1)
        assert cli.lookup(args)["error"]["code"] == 6


def check_empty_results():
    with patch.object(cli, "fetch_text", return_value=PAGE.replace(CARD, "", 1)):
        assert cli.lookup(["--letter", "C"])["error"]["code"] == 6

    for bad in (PAGE.replace(CARD, "Unavailable"), PAGE.replace("<a ", "<article ", 1),
                PAGE.replace(CARD, CARD + CARD.replace("Card", "Carton").replace("First", "<del>First</del>"), 1)):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup(["--letter", "C", "--item", "coffee"])["error"]["code"] == 6


def check_redirects():
    from unittest import TestCase

    url = cli.PREFIX + "C"
    path, query = url.split("?")
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("%24", "$")
    invalid = (path, cli.PREFIX + "B", url + "&page=2", path + "/other?" + query)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (PAGE.encode(), "text/html", canonical)
        assert cli.fetch_text(url) == PAGE
        for final in invalid:
            fetch.return_value = (PAGE.encode(), "text/html", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_hidden_heading()
    check_redirects()
    check_empty_results()
    check_cross_reference()
    check_plural()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("letter_and_summary")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
