#!/usr/bin/env python3
"""Offline repository and sKids programme hours contracts."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_menu():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    menu = (root / "menu.html").read_text()
    page = (root / "site.html").read_text()

    def reply(body, slug=""):
        return body.encode(), "text/html", cli.BASE + slug

    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(menu)) as fetch:
        code, result = run("--search", "‘Eāst–Auckland’")
        assert code == 0 and result["results"][0]["areas"] == ["Auckland", "East Auckland"]
        assert run("--search", "St")[0] == 2  # don't match East
        fetch.return_value = reply(menu.replace(">Botany Downs<i", ">St Josephs &ndash; Takapuna<i"))
        assert run("--search", "St. Joseph’s — Takapuna")[1]["results"][0]["slug"] == "botany-downs"
        for bad in (menu.replace("botany-downs/", "bad/path/"), menu.replace(">Botany Downs<i", ">�<i"),
                    menu.replace(cli.BASE + "botany-downs/", "#"), menu.replace('href="' + cli.BASE + 'botany-downs/"', "")):
            fetch.return_value = reply(bad)
            code, result = run("--search", "Canterbury")
            assert code == 0 and [r["slug"] for r in result["results"]] == ["addington"]
            assert result["meta"]["skipped_count"] == 1 and result["meta"]["skipped"][0]["position"] == 2
        code, result = run("--search", "Botany")
        assert code == 6 and result["meta"]["skipped"][0]["name"] == "Botany Downs"
        assert run("--site", "Botany Downs")[0] == 6
        for bad in (menu.replace(">Locations<", ">Elsewhere<"),
                    menu.replace("</i></a>", "</i>", 1), menu.replace("</ul></li>", "</ul></li></ul>", 1)):
            fetch.return_value = reply(bad)
            assert run("--search", "Botany")[0] == 6
        fetch.return_value = (menu.encode(), "text/html", cli.BASE.rstrip("/"))
        assert run("--search", "Botany")[0] == 6
        fetch.return_value = reply(menu.replace(">Botany Downs<i", ">Addington<i"))
        assert run("--site", "ADDINGTON")[0] == 2
        # A placeholder with the same full name still makes the name ambiguous.
        conflict = menu.replace(">Botany Downs<i", ">Addington<i").replace(cli.BASE + "botany-downs/", "#")
        fetch.return_value = reply(conflict)
        assert run("--site", "Āddington")[0] == 2
        fetch.side_effect = [reply(conflict), reply(page, "addington/")]
        assert run("--site", "addington")[0] == 0
        # The last unclosed anchor must not silently disappear from the count.
        fetch.side_effect = [reply(menu.replace("</a>\n</ul></li></ul>", "\n</ul></li></ul>"))]
        assert run("--search", "Canterbury")[0] == 6
        fetch.side_effect = [reply(menu), reply(page, "addington/")]
        assert run("--site", "‘Āddington’")[1]["results"][0]["slug"] == "addington"
        fetch.side_effect = cli.nzfetch.UnexpectedReply("Bad redirect")
        assert run("--search", "Auckland")[0] == 6


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    check_menu()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
