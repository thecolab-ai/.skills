#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

import cli
from smoke_test import FIXTURES, check_fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_fares():
    page = (FIXTURES / "tiwi.html").read_text()
    url = cli.BASE + cli.PAGES["tiwi"]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (page.encode(), "text/html", url + "?other")
        assert invoke("tiwi")[0] == 6
        fetch.return_value = (page.replace("*First", "").encode(), "text/html", url)
        assert invoke("tiwi")[0] == 6  # A double star cannot explain a single one.
        for bad in (page + '<a rel = "next">2</a>',
                    page.replace("One way", "<del>One way</del>"),
                    page.replace("*First", "<del>*First</del>")):
            fetch.return_value = (bad.encode(), "text/html", url)
            assert invoke("tiwi")[0] == 6
        fetch.return_value = (page.replace("Multi-ticket", "Multi–ticket").encode(), "text/html", url)
        code, data = invoke("“Tīwi—Islands”")
        assert code == 0 and not data["meta"]["partial"]
        assert data["results"][-1]["fares"]["Multi-ticket"] == "1,234.50"
        assert cli.area_name("Groote Eylandt") == "groote"
        for old, new, position in [("$1.10", "", 2), ("$2.00", "TBC", 1),
                                   ("<td>Group</td>", "", 4), ("$2.20", "<s>$2.20</s>", 2),
                                   ("$1.20", "�", 3), ("Group", "G&#xfffd;", 4),
                                   ("Example</td>", "$2.00</td>", 1),
                                   ("<tr><td>Group", '<tr style="text-decoration:line-through"><td>Group', 4)]:
            fetch.return_value = (page.replace(old, new).encode(), "text/html", url)
            code, data = invoke("tiwi")
            m = data["meta"]
            assert code == 0 and m["partial"] and m["skipped_count"] == 1
            assert m["listed"] == 5 and m["returned"] == len(data["results"]) == 4
            assert m["skipped"][0]["row"] == position and m["skipped"][0]["section"] == "Ferry fares"
            if old in ("<td>Group</td>", "Example</td>"):
                assert m["skipped"][0]["label"] is None
            assert data["results"][-1]["label"] == "Multiple^"
        fetch.return_value = (page.replace("Group", "Example").encode(), "text/html", url)
        code, data = invoke("tiwi")
        assert code == 0 and [s["row"] for s in data["meta"]["skipped"]] == [1, 4]
        assert all(r["label"] != "Example" for r in data["results"])
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["tiwi"]) == 0
        assert "Skipped Ferry fares row 4 Example" in out.getvalue()
        repeated = page.replace("Example*</td><td>$1.10</td><td>$2.20", "Example</td><td>$1.00</td><td>$2.00")
        fetch.return_value = (repeated.encode(), "text/html", url)
        assert invoke("tiwi")[1]["meta"]["skipped_count"] == 1


if __name__ == "__main__":
    check_fares()
    page = (FIXTURES / "tiwi.html").read_text().replace("2026", "2023")
    assert cli.parse(page, "tiwi", cli.datetime(2026, 12, 20, tzinfo=cli.timezone.utc))[3]
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
