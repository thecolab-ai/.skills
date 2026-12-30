#!/usr/bin/env python3
"""Offline repository and NT possession limits contracts."""
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


def check_answers():
    from smoke_test import run, table

    fish = [["Sample reef", "3", "Yes", "Vessel rule."]]
    fish += [[f"Sample fish {i}", "1", "No", "n/a"] for i in range(16)]
    fish[1][0] = "Sample sharks excluding protected species"
    fish.append([cli.OTHER, "5", "", ""])
    bodies = [table(0, fish), table(1, [[f"extra {i}", "1", "n/a"] for i in range(9)]),
              "<p>Example vessels</p>" * 3,
              "<p>Protected</p><ul><li>Sample ray</li><li>Giant clams.</li>"
              "<li>Sawfish</li><li>northern river and speartooth sharks</li></ul><p>Release</p>",
              "<p>Detached swim bladders</p>" * 6]
    page = ('<meta name="dcterms.modified" content="2025-01-01 10:00:00"><h1>Possession limits for fish</h1>'
            '<p>15 fish outside permanent place of residence</p>')
    for title, body in zip(cli.SECTIONS, bodies):
        page += f'<h3 class="card-header">{title}</h3><div class="card-body">{body}</div>'
    page += "</html>"
    with patch.object(cli, "fetch_page", return_value=page) as fetch:
        for query in ("sawfish", "giant–clām", "protected species", "northern river shark",
                      "swim bladder", "detached swim bladders"):
            code, data = run(query)
            assert not code and len(data["results"]) == 1
            row = data["results"][0]
            key = "swim_bladders" if "bladder" in query else "protected_species"
            assert "Giant clams" in data["meta"]["protected_entries"]
            assert row["special_controls"] == data["meta"][key]
            assert row["personal_possession_limit"] is None and row["record_type"] == "rule"
        assert run("not listed")[0] == 2
        for damaged in (page.replace("Release", "&nbsp;"),
                        page.replace("Example vessels", "", 1),
                        page.replace("Detached swim bladders", ""),
                        page.replace("Sawfish", "Sawfish<li>Lost item")):
            fetch.return_value = damaged
            assert run("reef")[0] == 6 and run("swim bladders")[0] == 6
        fetch.return_value = page.replace("<li>", '<li class="item">')
        assert run("sāwfish")[1]["results"][0]["species"] == "Sawfish"
        fetch.return_value = page.replace("</td></tr>", "</td>Extra restriction</tr>", 1)
        assert run("reef")[0] == 6
        assert run("Sample")[1]["meta"]["skipped"] == 1
        fetch.return_value = page.replace("<li>Sample ray</li>", "<li></li>")
        assert run("reef")[0] == 6
        fetch.return_value = page.replace(cli.OTHER, "Missing general")
        assert run("reef")[0] == 6
        for bad in ("<td>Sample reef</td><td>3</td>", "<td>Sample reef</td><td>?</td><td>No</td><td>n/a</td>"):
            fetch.return_value = page.replace("<td>Sample reef</td><td>3</td><td>Yes</td><td>Vessel rule.</td>", bad)
            code, data = run("Sample")
            assert not code and len(data["results"]) == 16
            assert data["meta"]["skipped"] == 1 and "Sample reef" in data["warnings"][0]
            assert run("reef")[0] == 6 and run("not listed")[0] == 6
        extra = '<tr class="added"><td>Bad fish</td></tr>'
        fetch.return_value = page.replace("</tbody>", extra + "</tbody>", 1)
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["sawfish"]) == 0
        assert "Skipped rows 1" in out.getvalue() and "Bad fish" in out.getvalue()
        assert "Matched rule | Sawfish" in out.getvalue() and "Release" in out.getvalue()
        fetch.return_value = page.replace("<tbody>", "<tbody>" + extra, 1)
        code, data = run("Sample")
        assert not code and data["meta"]["total"] == 28 and data["meta"]["skipped"] == 1
        fetch.return_value = page.replace("</tbody>", "Maintenance</tbody>")
        assert run("Sample")[0] == 6
        fetch.return_value = page.replace("Sample reef", "")
        code, data = run("Sample")
        assert not code and "row 1" in data["warnings"][0]


if __name__ == "__main__":
    check_answers()
    check_redirects()
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
