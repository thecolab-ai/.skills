#!/usr/bin/env python3
"""Check repository contracts and run the offline Coffee Club fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path

from unittest.mock import patch

import cli
from smoke_test import FIXTURES, fixtures
from contract_test import audit_skill


def check_redirects():
    page = (FIXTURES / "menu.html").read_bytes()
    for final, code in ((cli.BASE + "classics", 0), (cli.BASE, 6)):
        reply = page.replace((cli.BASE + "classics/").encode(), final.encode()) if not code else page
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(reply, "text/html", final)):
            assert cli.lookup(["classics"]).get("error", {}).get("code", 0) == code


def check_search():
    page = (FIXTURES / "menu.html").read_text()
    detail = "Served with jalapeño &amp; aioli"
    page = page.replace("<p><strong>$12</strong></p></div></div>",
                        '<p><strong>$12</strong></p></div></div>'
                        '<div class="elementor-widget-text-editor" data-widget_type="text-editor.default">'
                        f'<div class="elementor-widget-container"><p>{detail}</p></div></div>')
    with patch.object(cli, "fetch", return_value=page):
        def search(term, *extra):
            return cli.lookup(["classics", "--search", term, *extra])

        first, = search("“first” and lāst")["results"]
        assert first["name"] == "First & Last" and first["price_nzd"] == "12"
        assert first["description"] == "Served with jalapeño & aioli"
        with redirect_stdout(StringIO()) as output:
            assert cli.main(["classics", "--search", "first"]) == 0
        assert first["description"] in output.getvalue()
        assert search("jalapeno")["error"]["code"] == 2
        assert search("Jalapeno–and–Aioli", "--include-description")["results"] == [first]
        assert search("second", "--include-description")["results"] == [
            {"name": "Second Example", "price_nzd": "14.50"}]
        assert search("mobile", "--include-description")["error"]["code"] == 2
    with patch.object(cli, "fetch", return_value=page.replace("Second Example", "Club Sandwich")):
        assert [row["name"] for row in search("and")["results"]] == ["First & Last", "Club Sandwich"]
    with patch.object(cli, "fetch", return_value=page.replace(detail, "Extra $2")):
        result = cli.lookup(["classics"])
        assert result["meta"]["skipped"] == [{"position": 1, "name": "First & Last"}]
        assert result["results"][0]["name"] == "Second Example"


if __name__ == "__main__":
    check_search()
    check_redirects()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("menu, prices and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
