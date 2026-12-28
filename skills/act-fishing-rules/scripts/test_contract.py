#!/usr/bin/env python3
"""Offline repository and ACT fishing contracts."""
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, fixture_page, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.URL
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", canonical)) as response:
        assert cli.fetch_text(url) == "page"
        response.return_value = (b"page", "text/html", url.removesuffix("/") + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a different page")


def check_species():
    page, _, _ = fixture_page()
    page = page.replace("Golden Perch</td>", 'Golden Perch<img alt="Golden Perch - commonly known as &quot;yellowbelly,&quot; here"></td>')
    page = page.replace("Cold Crayfish (Murunung)</td>", 'Cold Crayfish (Murunung)<img alt="Alpine Spiny Crayfish - sample"></td>')
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        trout, = run("rainbow trout")[1]["results"]
        assert run("Brown–trōut")[1]["results"] == [trout]
        assert "combined" in trout["daily_limit"] and "Trout Waters" in trout["fishing_season"]
        assert run("yellowbelly")[1]["results"][0]["species"] == "Golden Perch"
        assert run("alpine spiny")[1]["results"][0]["description"] == "Description omitted"
        assert [r["cod_comparison"] for r in run("cod")[1]["results"]] == ["Description omitted"] * 2
        with redirect_stdout(StringIO()) as out:
            assert cli.main([]) == 0
        assert "Other labels yellowbelly" in out.getvalue()
        assert "Cod comparison Description omitted" in out.getvalue()
        fetch.return_value = page.replace("<th>Size</th>", "<th><del>Size</del></th>")
        assert run("cod")[0] == 6
        for old, new in (("Trout Cod (Gudu)</td>", "Silver Perch (Dhingur)</td>"),
                         ("Murray Cod (Mangi)</td>", "Golden Perch</td>"),
                         ("<table>", '<table style="text-decoration:line-through">'),
                         ("<tbody>", "<tbody hidden>"),
                         ("<th>Size", '<th style="display:none">Size'),
                         ("closed season", "<span hidden>closed season</span>")):
            fetch.return_value = page.replace(old, new, 1)
            assert run("cod")[0] == 6, new
        for bad, label in [
            (page.replace("30 cm minimum", '<span style="display:none">30 cm minimum</span>'), "Golden Perch"),
            (page.replace("<td>30 cm minimum</td>", ""), "Golden Perch"),
            (page.replace("Description omitted", "", 1), "Cold Crayfish"),
            (page.replace("55 cm to 75 cm", "<del>55 cm to 75 cm</del>"), "Murray Cod"),
            (page.replace("30 cm minimum", "\ufffd"), "Golden Perch"),
            (page.replace("Carp", ""), "Pest Species row 1"),
        ]:
            fetch.return_value = bad
            code, data = run()
            assert code == 0 and len(data["results"]) == 12 and data["meta"]["skipped"] == 1
            assert label in data["warnings"][0]
            assert run(label)[0] == 6 and run("unlisted")[0] == 6


if __name__ == "__main__":
    check_species()
    check_redirects()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
