#!/usr/bin/env python3
"""Offline CLI contract and area listing tests."""
from pathlib import Path

from smoke_test import check_fixtures
from contract_test import run_contract_test

import cli
assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import json

    fixtures = Path(__file__).parents[1] / "tests/fixtures"
    sample = (fixtures / "selwyn.html").read_text()
    for council, name, query in (
            ("selwyn", "East/West", "“Eāst–West”"),
            ("marlborough", "A &amp; P Park (Town)", "A&P Park Town"),
            ("marlborough", "A &amp; P Park (Town)", "A and P Park Town")):
        page = (fixtures / (council + ".html")).read_text().replace("Sample Reserve", name)
        with patch.object(cli, "fetch_text", return_value=page):
            found = cli.lookup([council, "--search", query])
            assert found["meta"]["returned"] == 1 and found["results"][0]["listed_status"] == "Open"
    with patch.object(cli, "fetch_text", return_value=sample):
        assert cli.lookup(["selwyn", "--search", "(/)"])["error"]["code"] == 2
    names = sample.replace("Sample Reserve", "Portland Rec Reserve").replace("Other Park", "A &amp; P Park")
    with patch.object(cli, "fetch_text", return_value=names):
        assert [r["ground"] for r in cli.lookup(["selwyn", "--search", "&"])["results"]] == ["A & P Park"]
        assert cli.lookup(["selwyn", "--search", "land"])["meta"]["returned"] == 1
    with patch.object(cli, "fetch_text", return_value=sample.replace("Open", "<!--Open-->")):
        assert cli.lookup(["selwyn"])["results"][0]["listed_status"] is None
    with patch.object(cli, "fetch_text", return_value=sample.replace("<tbody><tr>", "<tbody><!--<tr>").replace(
            "</tr>\n<tr>", "</tr>-->\n<tr>")):
        assert cli.lookup(["selwyn", "--search", "sample"])["meta"]["no_match"]
    for council in ("selwyn", "marlborough"):
        page = (fixtures / (council + ".html")).read_text()
        blank = page.split("<tbody>")[0] + "<tbody></tbody>" + page.split("</tbody>")[1]
        with patch.object(cli, "fetch_text", return_value=blank):
            for flags in ([], ["--json"]):
                with redirect_stdout(StringIO()) as out:
                    assert cli.main([council, *flags]) == 0 and "No grounds listed" in out.getvalue()
                    if flags:
                        assert json.loads(out.getvalue())["results"] == []
        for bad in (page + '<link rel = "nofollow NEXT" href="?p=2">',
                    blank.replace("</table>", "</table><p>Unable to load results</p>"),
                    blank.replace("</tbody>", "unavailable</tbody>"), page.replace("<tr>", "<other>")):
            with patch.object(cli, "fetch_text", return_value=bad):
                assert cli.lookup([council])["error"]["code"] == 6
    index, data = [json.loads((fixtures / f"empty-{part}.json").read_text()) for part in ("ids", "features")]
    for final, expected in ((cli.DATA.replace("%2C", ","), 0), (cli.DATA.split("?")[0], 6),
                            (cli.DATA.replace("1%3D1", "1%3D0"), 6), (cli.DATA + "&where=1%3D1", 6)):
        replies = [(json.dumps(index).encode(), "application/json", cli.IDS),
                   (json.dumps(data).encode(), "application/json", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            result = cli.lookup(["whangarei"])
            assert result.get("error", {}).get("code", 0) == expected
    for suffix, expected in (("/", 0), ("/other", 6)):
        final = cli.SOURCES["selwyn"][1] + suffix
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample.encode(), "text/html", final)):
            result = cli.lookup(["selwyn", "--search", "absent"])
            assert result.get("error", {}).get("code", 0) == expected
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=[index, data]), redirect_stdout(StringIO()) as out:
            assert cli.main(["whangarei"] + flags) == 0
        assert "No grounds listed" in out.getvalue()
    legacy = dict(json.loads((fixtures / "fields.json").read_text()), features=[])
    with patch.object(cli, "fetch_json", side_effect=[index, legacy]):
        assert cli.lookup(["Whangārei"])["meta"]["total"] == 0
    for replies in ([index, dict(legacy, fields=[])], [index, dict(legacy, next="page2")],
                    [index, dict(data, error={})], [dict(index, objectIds=[1]), data],
                    [index, dict(data, exceededTransferLimit=True)], [index, dict(data, uniqueIdField=None)],
                    [index, json.loads((fixtures / "fields.json").read_text())]):
        with patch.object(cli, "fetch_json", side_effect=replies):
            assert cli.lookup(["whangarei"])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=sample.replace("Sample", "<s>Sample</s>")):
        assert cli.lookup(["selwyn", "--search", "sample"])["error"]["code"] == 6


def check_api_errors():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import json

    def response(url, **options):
        body = {"error": {"code": status, "message": "Service error", "details": []}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main(["whangarei", "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    check_empty_listing()
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
