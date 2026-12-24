#!/usr/bin/env python3
"""Verify Tasmanian inland and marine licence schedules."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(mode):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([mode, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    inland = ("When and where do I need an angling licence? separate licence for whitebait under 14 "
              "Seniors Card Health Care Cards do not qualify 1 August to 31 July No fee for junior angling licences "
              "The full price list for the 2021-22 season")
    for i, (heading, total) in enumerate(cli.INLAND.items()):
        label = "Fee type" if i == 3 else "Licence type"
        columns = "<th>1 Rod</th><th>2 Rods</th>" if i < 3 else "<th>Fee</th>"
        inland += f"<h4>{heading}</h4><table><thead><tr><th>{label}</th>{columns}</tr></thead><tbody>"
        for j in range(total):
            if i < 3:
                inland += sample["inland_row"].replace("Example", f"Example {j}")
            else:
                inland += f"<tr><td>Example {j}</td><td>No Fee</td></tr>"
        inland += "</tbody></table>"
    inland += "</html>"
    sea = ("current licensing year is 1 November 2021 - 31 October 2022. "
           "Licences are valid from the date of purchase until 31 October 2022. Short term licences unavailable. OR: "
           "What fishing requires a licence? rod and line Lobster* Abalone* Scallop* Graball* Mullet* Beach Seine "
           "Set Line* *not available to children Aboriginal fishers Unique Identifying Code Freshwater fishing "
           "Licence fees<table>" + sample["sea_row"] +
           "<tr><td>Concession Licence: Health Care Card holders are not eligible</td>"
           "<td>$7.00 ($5.00 + $2.00) Each additional licence type $2.00</td></tr>"
           "<tr><td>Adding a licence type (after initial purchase)</td>"
           "<td>$4.00 ($2.00 + $2.00)</td></tr></table></html>")
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        assert run("offshore")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = inland
        code, data = run("inland")
        assert not code and data["meta"]["total"] == 19 and data["meta"]["latest_data"] == "2021-08-01"
        assert data["results"][0]["charges"] == {"1 Rod": "$14.10", "2 Rods": "$19.10"}
        assert data["results"][-1]["charges"] == {"Fee": "No Fee"}
        fetch.return_value = sea
        code, data = run("sea")
        assert not code and data["meta"]["returned"] == 3 and "$4.00" in data["results"][2]["charges"]["Fee"]
        assert "not eligible" in data["results"][1]["category"]
        for mode, page, last in (("sea", sea, 10), ("inland", inland, 7)):
            assert "Outside" in cli.lookup(mode, page, date(2022, last + 1, 1))[1]["warning"]
            assert "Outside" not in cli.lookup(mode, page, date(2022, last, 31))[1]["warning"]
            for bad in ("", page[:-8], page.replace("</tr>", "", 1), '<a rel="next">' + page,
                        page.replace("</html>", "<a class='next' href='?page=2'>More</a></html>")):
                fetch.return_value = bad
                assert run(mode)[0] == 6
        for bad in (sea.replace("not eligible", ""), sea.replace("$7.00", ""), sea.replace("Mullet*", "Mullet")):
            fetch.return_value = bad
            assert run("sea")[0] == 6
        for bad in (inland.replace("2 Rods", "1 Rod"), inland.replace("2021-22", "2021-23"),
                    inland.replace("Other Fees", "Other"), inland.replace("$14.10", "")):
            fetch.return_value = bad
            assert run("inland")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("sea")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("inland")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("sea")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture fees, licence years, conditions and errors")
    for mode in cli.SOURCES:
        code, data = run(mode)
        if code:
            skip = code in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", mode, data["error"]["message"])
            if not skip:
                return 1
            continue
        assert data["results"] and data["meta"]["conditions"]
        print("[PASS] live", mode, data["meta"]["latest_data"], data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
