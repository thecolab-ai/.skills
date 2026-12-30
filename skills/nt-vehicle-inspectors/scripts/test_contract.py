#!/usr/bin/env python3
"""Audit the skill and exercise inspector directory without network access."""
from contextlib import redirect_stderr, redirect_stdout
import io
from unittest.mock import patch
import re
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def check_empty():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    legend = "<br />".join(f"{letter}&nbsp;- Test {letter}" for letter in "ABCDEFGV")
    blocks = "".join(f'<h2><a>{area}</a></h2>{data["table"]}' for area in cli.AREAS)
    page = (f'<meta name="dcterms.modified" content="{data["modified"]}"/>\nPage generated: {data["generated"]}\n'
            '<h1>Find an authorised vehicle inspector</h1><h2>Where to book</h2>'
            f'<p>The following are the vehicle categories:</p><p>{legend}</p>{blocks}<h2>Contact</h2></html>')

    def run(*flags, source=page, code=0):
        response = (source.encode(), "text/html", cli.URL)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=response), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags, "--json"]) == code
        return json.loads(out.getvalue())

    for query, heading in [("Pālmerston", "Palmerston/Yarrawonga"), ("Nightcliff", "Coconut Grove/Nightcliff"),
                           ("Jabiru / Bathurst", "Jabiru/Bathurst"), ("Bathurst", "Jabiru/Bathurst")]:
        found = run("--area", query, "--category", "g")
        assert [r["area"] for r in found["results"]] == [heading]
        assert "Combined area" in found["meta"]["warning"]
    for bad in (page.replace("<td>Test Street</td>", "", 1), page.replace("<tbody><tr>", "<tbody><tr hidden>", 1),
                page.replace("Test Street", "Test Str\ufffdet", 1)):
        found = run("--area", "Alice Springs", source=bad)
        assert found["meta"]["skipped"] == 1 and len(found["results"]) == 2
        assert "Example A & B" in found["warnings"][0]
        miss = run("--area", "Alice Springs", "--category", "F", source=bad, code=6)
        assert miss["warnings"] == found["warnings"] and miss["meta"]["skipped"] == 1
    run("--search", "missing", source=page.replace("Test Street", "", 1), code=6)
    run(source=page.replace("Test A", "Test \ufffd", 1), code=6)
    run(source=page.replace("</html>", "<a REL='next'>Next</a></html>"), code=6)
    unreadable = page.replace("0000 000 000", "0000 00\ufffd 000", 1)
    listing, = run("--area", "Alice Springs", "--category", "F", source=unreadable)["results"]
    assert listing["phone"] is None
    missing = page.replace("Test Street", "", 1)
    run("--search", "missing", "--category", "G", source=missing, code=2)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(missing.encode(), "text/html", cli.URL)), \
            redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--search", "missing"]) == 6
        assert "Example A & B" in err.getvalue() and "location unknown" in err.getvalue()
    run(source=page.replace("<h2>Where to book</h2>", "<h2>Where to book</h2>Under maintenance"), code=6)

    blank = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
    partial = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", page, count=1, flags=re.S)
    reply = (partial.encode(), "text/html", cli.URL)
    for flags, count in [([], 3 * (len(cli.AREAS) - 1)), (["--area", "Dārwin"], 3)]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(flags + ["--json"]) == 0
        data_out = json.loads(out.getvalue())
        assert len(data_out["results"]) == count and data_out["meta"]["partial"]
        assert "Alice Springs" in data_out["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()):
        assert cli.main(["--search", "missing", "--json"]) == 6
    for source in (blank, partial):
        reply = (source.encode(), "text/html", cli.URL)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--area", "Alice Springs", "--json"]) == 6
        assert json.loads(out.getvalue())["error"]["code"] == 6
    for bad in (page.replace("<tr>", "<row>"), page.replace(";F;", ";X;", 1),
                blank.replace("<tbody>", "Unavailable<tbody>"), blank.replace("</table>", "<a rel='next'></table>")):
        reply = (bad.encode(), "text/html", cli.URL)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()):
            assert cli.main(["--search", "missing", "--json"]) == 6


def main():
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "over a day ago" in exercise_fixtures()["meta"]["warning"]
        result["checks"].append("directory_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    import cli
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    raise SystemExit(main())
