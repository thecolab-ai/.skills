#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    check_fixture()
    from smoke_test import FILES, invoke, cli, patch
    page = (FILES / "events.html").read_text().replace("2027", "2024")
    start = page.index('<div class="special-offers__show ')
    empty_page = page[:start] + page[page.index("</section>", start):]
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty_page):
        code, empty = invoke("--show", "example")
        if code != 3:
            assert code == 0 and empty["results"] == [] and "no voucher shows" in empty["meta"]["notice"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, old = invoke("--search", "Énsemble")
        if code != 3:
            assert code == 0 and "Past festival" in old["meta"]["notice"]
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
