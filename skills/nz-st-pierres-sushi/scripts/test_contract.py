#!/usr/bin/env python3
"""Offline weekday cross-check and menu tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def check_fixtures():
    menu = (FIXTURES / "menu.html").read_text(encoding="utf-8")
    home = (FIXTURES / "home.html").read_text(encoding="utf-8")
    card = re.search(r'<article class="product"><a.*?</article>', menu, re.S)[0]
    slide = re.search(r'<h5>.*?</p>', home)[0]
    menu = menu.replace(card, "".join(card.replace("Monday", d).replace("sample", d.lower())
                                      for d in cli.DAYS))
    home = home.replace(slide, "".join(slide.replace("Monday", d) for d in cli.DAYS))

    def run(args, code=0, pages=None):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=pages or [menu, home]), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"] == cli.MENU and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["paging_complete"] and data["meta"]["menu_count"] == 9
        return data["results"]

    assert len(run([])) == 9
    offer, = run(["--day", "tuesday"])
    assert offer["price_nzd"] == "8.40" and offer["size"] == "8 PIECES" and offer["weekday"] == "Tuesday"
    regular, = run(["--search", "salmon"], pages=[menu])
    assert regular["price_nzd"] is None and regular["size"] == "5PCS / 6PCS"
    changed = menu.replace('class="module-category">Salmon', 'class="module-category new">Salmon')
    chicken, = run(["--search", "chicken"], pages=[changed])
    assert chicken["name"] == "Chicken Roll"
    assert run(["--search", "salmon"], pages=[changed]) == [regular]
    missing = menu.replace('<h2 class="module-category">Salmon</h2>', "")
    run(["--search", "chicken"], 6, [missing])
    run(["--day", "today"], 2)
    run(["--search", "unknown"], 2)
    run(["--search", " "], 2)
    for old, new in (("Monday", "Sunday"), ("weekday", "label"), ("</html>", ""),
                     ("<h3>", "<h4>"), ("</html>", '<a rel="next">Next</a></html>')):
        run([], 6, [menu.replace(old, new, 1)])
    for old, new in (("8.40", "9.50"), ("Sample Roll", "Different Roll"), ("8 PIECES", "")):
        run([], 6, [menu, home.replace(old, new, 1)])
    run([], 4, [cli.nzfetch.Blocked("challenge")])
    run([], 5, [menu, cli.nzfetch.FetchError("timeout")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run([], 4, [limited])["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("menu_and_offers")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
