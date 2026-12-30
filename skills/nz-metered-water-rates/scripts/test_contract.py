#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from contextlib import redirect_stdout
import io
from pathlib import Path
from unittest.mock import patch

import cli

from smoke_test import FIXTURES, check_fixtures, invoke
from contract_test import run_contract_test


def check_answers():
    tasman = (FIXTURES / "tasman.html").read_text()
    for old, new, skipped in [("$112.00", "", "Urban metered except Motueka"),
                              ("2.48", "unknown", "Motueka metered")]:
        result = invoke("“Tāsmān”", tasman.replace(old, new).replace("Motueka's", "Motueka’s"))
        assert result["meta"]["skipped"] == 1 and result["meta"]["skipped_items"] == [skipped]
        assert len(result["results"]) == 1 and result["results"][0]["supply"] != skipped
    invoke("tasman", tasman.replace("$", ""), 6)
    for line in tasman.splitlines():
        if line.startswith("<p>All urban"):
            copy = line.replace("112.00", "100.00").replace("3.01", "5.00")
            invoke("tasman", tasman.replace(line, line + copy), 6)
    invoke("tasman", tasman, 6, final="https://www.tasman.govt.nz/")
    page = (FIXTURES / "whangarei.html").read_text().replace("2026-27", "2026–27").replace("&ndash;", "-")
    special = """<h2>Special meter reading</h2><table><tr><th></th><th>Amount</th></tr>
    <tr><td>For special meter readings requested by customers for each meter reading outside the normal
    reading cycle</td><td>$12.00</td></tr></table>"""
    page = page.replace("</body>", special + "</body>")
    data = invoke("“Whangārei”", page)
    assert data["meta"]["special_meter_reading"]["amount_nzd"] == "12.00"
    assert data["results"][0]["nzd_per_m3"] == "3.90"
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["whangarei"]) == 0
    assert "outside the normal reading cycle NZD 12.00" in out.getvalue()
    double = page.replace(special, special + special)
    assert invoke("whangarei", double)["meta"]["skipped_items"] == ["Special meter reading"]
    bad = invoke("whangarei", page.replace("$12.00", "TBC"))
    assert bad["meta"]["skipped_items"] == ["Special meter reading"] and bad["results"] == data["results"]
    for broken in (page.replace("cycle</td><td>", "cycle</td></tr><tr><td>"),
                   page.replace("$12.00", "<del>$12.00</del>"),
                   page.replace("$12.00", "$12.00</td><td>$99.00")):
        bad = invoke("whangarei", broken)
        assert "special_meter_reading" not in bad["meta"]
        assert bad["meta"]["skipped_items"] == ["Special meter reading"] and bad["results"] == data["results"]
    invoke("whangarei", page.replace("$91.00", "<s>$91.00</s>"), 6)
    withdrawn = invoke("tasman", tasman.replace("$112.00", "<del>$112.00</del>"))
    assert withdrawn["meta"]["skipped_items"] == ["Urban metered except Motueka"]


if __name__ == "__main__":
    check_answers()
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
