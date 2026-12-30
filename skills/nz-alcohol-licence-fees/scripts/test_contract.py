#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path

from smoke_test import check_fixtures
from contract_test import run_contract_test

import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    import re
    from smoke_test import FIXTURES, invoke
    for council in cli.SOURCES:
        page = (FIXTURES / f"{council}.html").read_text()
        empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
        assert page != empty
        invoke(council, empty, 6)
        invoke(council, page.replace("</html>", '<a href="?page=2" rel="nofollow next">More</a></html>'), 6)
        struck = page.replace("<tbody> <tr>", '<tbody> <tr style="text-decoration:line-through">', 1)
        result = invoke(council, struck)
        assert result["meta"]["skipped_count"] == 1
        assert all(r["fee_nzd"] != "$11.25" for r in result["results"])
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
