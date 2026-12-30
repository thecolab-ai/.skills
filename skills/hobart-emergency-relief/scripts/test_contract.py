#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

from smoke_test import FIXTURES, check_fixture, invoke, response

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty_listing():
    sample = (FIXTURES / "relief.html").read_text()
    empty = sample.split("Locations</h3>")[0] + "Locations</h3><h2>Frequently" + sample.split("<h2>Frequently")[1]
    mixed = sample.split("<ul>")[0] + "<ul></ul>" + sample.split("</ul>")[1]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(mixed)):
        code, data = invoke()
        assert code == 0 and len(data["results"]) == 3 and data["meta"]["partial"]
        assert data["meta"]["skipped"] == ["Huonville - Mobile Van", "Sorell - Mobile Van"]
        assert "van stops" in data["meta"]["warning"]
        assert invoke("--place", "Mōonah")[1]["results"] == data["results"][1:2]
        assert invoke("--place", "van")[0] == 6
    for page in (sample.replace("<p>", "<other>"), empty, mixed.replace("<ul></ul>", "<ul>Unavailable</ul>"),
                 mixed.replace("</html>", "<link rel = next href='/more'></html>"),
                 sample.replace("</html>", '<a href="?page=2" rel="nofollow next">More</a></html>'),
                 empty.replace("<h2>", "unavailable<h2>"), empty.replace("</html>", "<a rel='next'></a></html>")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(page)), redirect_stdout(StringIO()) as out:
            assert cli.main(["--json"]) == 6
        data = json.loads(out.getvalue())
        assert data["results"] == [] and data["error"]["code"] == 6


def check_places():
    page = (FIXTURES / "relief.html").read_text()
    page = page.replace("Example Hall", "12 Example Street, Hobart")
    page = page.replace("Sorell test stop", "Sorell stop at 11 Sunset Rd from")
    page = page.replace("questions</h2>", """questions</h2>
      <h3>Can I bring someone?</h3><p>Yes.</p><p>Friends welcome.</p>
      <h3>What is available?</h3><p>Sample packs may be available.</p>""")
    page = page.replace("</main>", "<p>Due to high demand, hours may change.</p></main>")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response(page)) as fetch:
        code, result = invoke("--place", "“12 Exāmple–St.”")
        assert code == 0 and result["results"][0]["place"] == "Hobart Office"
        assert result["meta"]["faq"] == {"Can I bring someone?": "Yes. Friends welcome.",
                                         "What is available?": "Sample packs may be available."}
        assert "hours may change" in result["meta"]["contact_note"]
        assert invoke("--place", "11 Sunset Road")[1]["results"][0]["place"] == "Sorell - Mobile Van"
        assert invoke("--place", "2 Example Street")[0] == 2
        assert invoke("--place", "Example Building")[1]["results"][0]["place"] == "Oatlands"
        assert invoke("--place", "Monday")[0] == 2 and invoke("--place", ".")[0] == 2
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["--place", "van"]) == 0
        assert "Friends welcome" in out.getvalue() and "high demand" in out.getvalue()
        fetch.return_value = response(page, cli.URL + "/maintenance")
        assert invoke()[0] == 6

        for bad in (page.replace("9am to 4pm", "unavailable"), page.replace("9am", "29am"),
                    page.replace("9am to 4pm", "4pm to 9am"),
                    page.replace("9am to 4pm", "4pm to 4pm"),
                    page.replace("9am to 4pm", "<del>9am to 4pm</del>"),
                    page.replace("9am to 4pm", '<span style="text-decoration:line-through">9am to 4pm</span>'),
                    page.replace("<p>9am to 4pm at Example Centre. Lunch 12pm to 1pm.</p>", "")):
            fetch.return_value = response(bad)
            code, result = invoke()
            assert code == 0 and len(result["results"]) == 4 and result["meta"]["partial"]
            assert result["meta"]["skipped"] == ["Moonah Office"] and result["meta"]["skipped_count"] == 1
            assert invoke("--place", "Moonah")[0] == 6
            assert invoke("--place", "van")[1]["meta"]["returned"] == 2
        stop = page.split("<li>")[1].split("</li>")[0]
        for bad in (page.replace("<li>" + stop + "</li>", ""), page.replace(stop, "<p>Huonville TBC</p>")):
            fetch.return_value = response(bad)
            code, result = invoke("--place", "van")
            assert code == 0 and result["meta"]["skipped"] == ["Huonville - Mobile Van"]
            assert len(result["results"]) == 1 and result["results"][0]["place"] == "Sorell - Mobile Van"
            assert invoke("--place", "Huonville")[0] == 6
        for bad in (page.replace("Sorell stop", "Huonville stop"), page.replace("<ul>", "<ol>"),
                    page.replace("am", "xx").replace("pm", "xx")):
            fetch.return_value = response(bad)
            assert invoke()[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    check_places()
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
