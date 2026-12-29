#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_empty():
    import cli
    from unittest.mock import patch

    import re
    from datetime import datetime
    from smoke_test import invoke
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 20, tzinfo=tz)

    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/beach.html").read_text()
    table = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
    empty = re.sub(r"var marker_beach.*", "", table).replace("1 swimming", "0 swimming")
    for bad in (empty, table.replace("1 swimming", "0 swimming"), empty.replace("0 swimming", "1 swimming"),
                empty.replace("</tbody>", "Unavailable</tbody>"), empty.replace("</html>", "<a rel='next'></a></html>")):
        with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_page", return_value=bad):
            assert invoke()[0] == 6
    with patch.object(cli, "datetime", Clock), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.SOURCE + "old")):
        assert invoke()[0] == 6


def check_beach_ends():
    import cli
    import re
    from datetime import datetime
    from unittest.mock import patch
    from smoke_test import invoke, FIXTURES

    page = (FIXTURES / "beach.html").read_text().replace("Example Beach", "Example Beach (west)")
    row = re.search(r"<tbody>(.*?)</tbody>", page, re.S)[1]
    popup = re.search(r"var marker_beach1.*", page)[0]
    page = page.replace("1 swimming", "2 swimming").replace("</tbody>", row.replace("west", "east") + "</tbody>")
    page = page.replace("</script>", popup.replace("west", "east").replace("beach1", "beach2") + "</script>")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_page", return_value=page) as fetch:
        clock.now.return_value = datetime(2026, 12, 20)
        for query in ("Example Beach west", "‘Exāmple–west’", "Example Beach (west)"):
            code, data = invoke("--site", query)
            assert not code and [r["site"] for r in data["results"]] == ["Example Beach (west)"]
        assert invoke("--site", "()")[0] == 2
        for old, new in (("Pollution likely", "Pollution unlikely"), ("11 Dec", "21 Dec"),
                         ("Latest result", "Other"), ('<td class="weekly">Pass</td>', ""),
                         ("var marker_beach1", "var marker_bay1"),
                         ("<h4>", "<h5>"), ("(west)</h4>", "(other)</h4>")):
            fetch.return_value = page.replace(old, new, 1)
            code, data = invoke()
            assert not code and [r["site"] for r in data["results"]] == ["Example Beach (east)"]
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 2
            assert meta["skipped_sites"] == ["Example Beach (west)"] and "west" in meta["warning"]
            assert invoke("--site", "west")[0] == 6
        # Missing location must not turn a grade into a site name.
        fetch.return_value = re.sub(r'<td class="location">.*?</td>', "", page, count=1)
        code, data = invoke()
        assert not code and data["meta"]["skipped_sites"] == ["table row 1"]
        # An unclosed extra cell can otherwise be swallowed into a valid label.
        fetch.return_value = page.replace('<td class="weekly">', '<td><td class="weekly">', 1)
        code, data = invoke()
        assert not code and data["meta"]["skipped_sites"] == ["Example Beach (west)"]


if __name__ == "__main__":
    check_empty()
    check_beach_ends()
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
