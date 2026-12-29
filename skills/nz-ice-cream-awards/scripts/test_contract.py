#!/usr/bin/env python3
"""Check historical award boundaries and medal labels offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/awards.html").read_text(encoding="utf-8")

    def run(args=(), code=0, page=source):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
                patch.object(cli, "TROPHIES", {"supreme": 1, "champion": 1}), \
                patch.object(cli, "CATEGORIES", [(1, 1, 0)]), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 4
        assert info["partial"] and info["paging_complete"] and info["latest_data"] == "2026"
        return data["results"]

    top, champion, gold, silver = run()
    assert top["entry"] == gold["entry"] == "Test Creamery, Mint"
    assert run(["--award", "gold", "--search", "mint"]) == [gold]
    assert run(["--category", "kids' choice", "--search", "cafe"]) == [champion]
    assert silver["award"] == "silver" and silver["entry"] == "Example Café Gold"
    for args in (["--award", "unknown"], ["--category", "missing"], ["--search", " "],
                 ["--search", "unknown"], ["--award", "bronze"]):
        run(args, 2)
    for old, new in (("2026", "2025"), ("</html>", ""), ("Gold Medals", "Silver Medals"),
                     ("79 gold", "78 gold"), ("Test Creamery, Mint", ""), ("Silver Medal", "New"),
                     ("Test Supreme Champion", "Test Champion"), ("No bronze medals awarded", "Winner"),
                     ("</html>", '<a rel="next">Next</a></html>'),
                     ("</html>", '<script></script ><a href="/two">Next</a><script></script></html>'),
                     ("</html>", '<a href="/two"><span>Next</span></a></html>')):
        run(code=6, page=source.replace(old, new, 1))
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("award_sections")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
