#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import sys

import cli
from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_missing_locations():
    from smoke_test import FIXTURES, invoke
    page = (FIXTURES / "car.html").read_text()
    front = page[:page.index(cli.PANEL + "<h2>Sample")]
    machines = page[page.index('<span class="emphasis-box-2">Parking machines'):]
    with patch.object(cli, "fetch_text", return_value=front + machines):
        assert invoke()[0] == 6


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


def check_location_names():
    from smoke_test import FIXTURES, invoke
    page = (FIXTURES / "car.html").read_text()
    for heading, term in [("Paterson Street East", "Paterson St. East"),
                          ("Invermay Road (Inveresk)", "Invermay Rd Inveresk"),
                          ("Cimitiere-Cameron Street", "Cimētiere–Cameron St"),
                          ("River Edge (Seaport)", "River’s Edge at Seaport")]:
        with patch.object(cli, "fetch_text", return_value=page.replace("Sample", heading)):
            code, doc = invoke("--name", term)
            assert not code and [r["name"] for r in doc["results"]] == [heading]
    with patch.object(cli, "fetch_text", return_value=page.replace("<h2>Sample", "<h2>")):
        code, doc = invoke()
        assert not code and doc["meta"]["skipped"] == ["location 1"]
        assert doc["meta"]["skipped_count"] == 1 and len(doc["results"]) == 2
        assert invoke("--name", "Sample")[0] == 6


def check_damaged_heading():
    from smoke_test import FIXTURES, invoke
    page = (FIXTURES / "car.html").read_text()
    for heading in ("Sam�le", "<del>Sample</del>", "<s>Old</s>Sample"):
        changed = page.replace("<h2>Sample</h2>", f"<h2>{heading}</h2>")
        with patch.object(cli, "fetch_text", return_value=changed):
            code, doc = invoke()
            assert code == 0 and doc["meta"]["skipped_count"] == 1
            assert len(doc["results"]) == 2 and invoke("--name", "Sam")[0] == 6


def check_page_path():
    from smoke_test import FIXTURES, invoke
    page = (FIXTURES / "car.html").read_text()
    with patch.object(cli, "fetch_text", return_value='<a href="/parking/page/2/">Next</a>' + page):
        assert invoke()[0] == 6


if __name__ == "__main__":
    check_damaged_heading()
    check_page_path()
    check_location_names()
    check_redirects()
    check_missing_locations()
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
