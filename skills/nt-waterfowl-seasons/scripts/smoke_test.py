#!/usr/bin/env python3
"""Check NT seasons, context and live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def sample_page():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(sample.read_text())
    page = ('<meta name="dcterms.modified" content="2026-09-11 12:53:57" />'
            '<h1>Magpie geese and waterfowl season dates</h1>'
            'hunting permit and parks pass. Example season will run from September.'
            '<h2>Hunting season dates</h2><h3>Hunting reserves</h3>'
            'open from 12 September 2026 on the following reserves:<ul>')
    page += "".join(values["reserve"].replace("Sample", f"Sample {i}") for i in range(4))
    page += "</ul><h3>Private land</h3>" + values["private"] + "<h2>Hunting hours</h2><ul>"
    page += "".join(f"<li>{m} - 6am to 6pm</li>" for m in cli.MONTHS)
    page += "</ul><h2>What you can hunt</h2><table><tr><th>" + "</th><th>".join(values["columns"]) + "</th></tr>"
    page += "".join(f"<tr><td>Species {i}</td><td>Bird {i}</td></tr>" for i in range(8))
    page += ("</table><h3>Daily bag limit</h3>The daily bag limit per hunter is: " + values["daily"]
             + " Away for 4 or more days maximum is 8 magpie geese and 16 other waterfowl."
             "<h3>Waterfowl permit return</h3></html>")
    return page


def fixtures():
    page = sample_page()
    before, _ = cli.parse(page, cli.datetime(2026, 12, 2, 17, 59, tzinfo=cli.ZONE))
    after, _ = cli.parse(page, cli.datetime(2026, 12, 2, 18, 1, tzinfo=cli.ZONE))
    assert "warning" not in before[0] and "passed" in after[0]["warning"] and "warning" not in after[-1]
    with patch.object(cli, "fetch_page") as fetch:
        assert run(" ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = page
        code, data = run("reserve")
        assert not code and data["meta"]["total"] == 5 and data["meta"]["returned"] == 4
        assert data["results"][0]["closes_at"] == "2026-12-02T18:00:00+09:30"
        assert data["meta"]["latest_data"] == "2026-09-11 12:53:57"
        assert run("private")[1]["results"][0]["opening_date"] == "2026-08-12"
        assert run("unlisted")[0] == 2
        for bad in ("", page[:-10], page.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                    page.replace("2026-09", "2099-09"), page.replace("Scientific name", "Title"),
                    page.replace("Sample 1", "Sample 2"), page.replace("December", "July"),
                    page.replace("October", "Other"), page.replace("hunting permit", "permit"),
                    page.replace("4 waterfowl", ""), page.replace("permission from the landholder", ""),
                    page.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run("reserve")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("reserve")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("reserve")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("reserve")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture calendar, exceptions and errors")
    code, data = run("reserve")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and data["meta"]["bag_limits"]
    print("[PASS] live NT reserves", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
