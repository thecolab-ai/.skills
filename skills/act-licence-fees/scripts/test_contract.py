#!/usr/bin/env python3
"""Audit the skill and exercise ACT fee tables without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("fee_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    from pathlib import Path
    from unittest.mock import patch
    import json
    import cli
    import re

    sample = json.loads((Path(__file__).parents[1] / 'tests/fixtures/source-sample.json').read_text())
    page = ("<html><h1>Driver licence fees</h1><main><h3>Fees</h3>" + sample["as_at"]
            + "".join(sample["tables"]) + "</main></html>")
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
    mixed = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, count=1, flags=re.S)
    with patch.object(cli, "fetch_text", return_value=mixed), redirect_stdout(StringIO()) as out:
        assert cli.main(["all", "--json"]) == 0
    data = json.loads(out.getvalue())
    assert len(data["results"]) == 13 and data["meta"]["partial"]
    assert "Learner licence fees" in data["meta"]["warning"]
    with patch.object(cli, "fetch_text", return_value=mixed), redirect_stdout(StringIO()):
        assert cli.main(["learner", "--json"]) == 6
        assert cli.main(["full", "--json"]) == 0
    for reply in ('<a rel = "next" href="?page=2">More</a>' + page,
                  '<a rel="nofollow NEXT" href="?page=2">More</a>' + page, empty,
                  page.replace("<main>", "<main hidden>"),
                  page.replace("<table>", "<div hidden><table>", 1).replace("</table>", "</table></div>", 1),
                  page.replace("<tr", "<other"), empty.replace("</tbody>", "unavailable</tbody>")):
        with patch.object(cli, "fetch_text", return_value=reply), redirect_stdout(StringIO()) as out:
            assert cli.main(["all", "--json"]) == 6
        assert json.loads(out.getvalue())["results"] == []


def check_redirects():
    import cli
    from unittest.mock import patch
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


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    import cli
    from unittest.mock import patch
    from argparse import Namespace
    with patch.object(cli, "fetch_text", return_value="page"), patch.object(
            cli, "parse", return_value=("2020-07-01", [{"group": "full"}], [], [])):
        result = cli.lookup(Namespace(group="all"))
        assert "Old schedule" in result["meta"]["warning"]

    raise SystemExit(main())
