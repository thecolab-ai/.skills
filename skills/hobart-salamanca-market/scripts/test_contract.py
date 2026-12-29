#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

def check_empty_listing():
    import cli
    import io
    import json
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import re
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/market.html").read_text()
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)

    hidden = page.replace("<table>", "<template><table>").replace("</table>", "</table></template>")
    for source, final, expected in ((empty, cli.URL, 0),
                                   ("Service unavailable" + empty, cli.URL, 6),
                                    ('<link rel="alternate next" href="/2">' + page, cli.URL, 6),
                                    (hidden, cli.URL, 6),
                                    (page.replace("<tr", "<item"), cli.URL, 6),
                                    (empty.replace("<tbody>", "<tbody>unable to load"), cli.URL, 6),
                                    (page, cli.URL + "/other", 6), (page, cli.URL + "/", 0)):
        response = source.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=response), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--json"]) == expected, out.getvalue()
        if expected:
            assert json.loads(out.getvalue())["error"]["code"] == expected
        elif response[0] == empty.encode():
            result = json.loads(out.getvalue())
            assert result["results"] == [] and "No stallholders listed" in result["meta"]["warning"]


def check_roster_answers(page):
    from unittest.mock import patch
    from smoke_test import invoke
    import cli

    def lookup(source, *args):
        reply = source.encode(), "text/html", cli.URL
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            return invoke(*args)

    directory = cli.URL + "/Casual-Stallholders"
    roster = page.replace("12.13", "269-270").replace("</html>", f'<a href="{directory}">List</a></html>')
    code, data = lookup(roster, "--site", "269–270")
    assert code == 0 and data["results"][0]["site"] == "269-270"
    assert data["meta"]["casual_directory_url"] == directory
    from contextlib import redirect_stdout
    from io import StringIO
    reply = roster.encode(), "text/html", cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(StringIO()) as out:
        assert cli.main(["--site", "269–270"]) == 0
    assert directory in out.getvalue() and "Example & Co" in out.getvalue()
    assert lookup(roster.replace("269-270", "269—270"), "--site", "269-270")[0] == 0
    assert lookup(roster, "--site", "269 – 270")[0] == 0
    assert lookup(roster, "--site", "269 270")[0] == 2
    assert lookup(page, "--site", "12.13-")[0] == 2
    assert lookup(page.replace("Example Honey", "Guitar Maintenance"), "--name", "Guitar Maintenance")[0] == 0
    assert lookup('<a href="?order=name&amp;page=2">Next</a>' + page)[0] == 6
    assert lookup(page, "--site", "PLAZA   3")[1]["meta"]["returned"] == 2
    assert lookup(page, "--name", "Exāmple and Co")[1]["results"][0]["site"] == "12.13"
    assert lookup(page, "--name", "&")[1]["meta"]["returned"] == 1
    for bad in (page.replace("12.13", ""), page.replace("<td>12.13</td>", ""),
                page.replace("/Find-a-stall/", "https://example.org/")):
        code, data = lookup(bad)
        assert not code and data["meta"]["returned"] == 2
        assert data["meta"]["skipped"] == ["row 1 (Example & Co)"]
        warning = data["meta"]["warning"]
        assert "Skipped 1" in warning and "Example & Co" in warning
        assert lookup(bad, "--name", "Example & Co")[0] == 6
    assert "Skipped 1" in lookup(page.replace("Honey", "Bread"))[1]["meta"]["warning"]
    assert lookup("Service unavailable" + page, "--name", "missing")[0] == 6
    assert lookup(page.replace("</tbody>", "<other>lost</other></tbody>"))[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    import cli
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/market.html").read_text()
    assert any(r["site"] == "269-270" for r in cli.parse(page.replace("12.13", "269-270"))[2])
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    check_roster_answers(page)
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
