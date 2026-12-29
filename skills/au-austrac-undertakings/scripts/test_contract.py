#!/usr/bin/env python3
"""Offline repository and AUSTRAC fixture checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import fixtures  # noqa: E402

if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    from datetime import date
    from unittest.mock import patch
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/register.html"
    import re
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", sample.read_text(), flags=re.S)
    mixed = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", sample.read_text(), count=1, flags=re.S)
    for page in (empty, mixed):
        with patch.object(cli, "fetch_text", return_value=page):
            if page == empty:
                assert cli.run([])["error"]["code"] == 6
            assert cli.run(["--section", "ongoing"])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=mixed):
        for args in ([], ["--section", "concluded"]):
            result = cli.run(args)
            assert len(result["results"]) == 4 and result["meta"]["partial"]
            assert "Ongoing" in result["meta"]["warning"]
        assert cli.run(["--name", "absent"])["error"]["code"] == 6
    for final, code in ((cli.URL + "/", 0), (cli.URL.rsplit("/", 1)[0], 6)):
        page = sample.read_text().replace(cli.URL, cli.URL + "/")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", final)):
            assert cli.run([], date(2026, 12, 23)).get("error", {}).get("code", 0) == code
    with patch.object(cli, "fetch_text", return_value=sample.read_text()):
        assert "stale" in cli.run(["--name", "Cústom-House"], date(2028, 1, 1))["meta"]["warning"]
    names = sample.read_text().replace("PayPal Australia", "Eastern &amp; Allied").replace(
        "Bank of Queensland Ltd", "Example Hotels (Bradbury) Pty. Limited")
    with patch.object(cli, "fetch_text", return_value=names):
        for query in ("Eastern and Allied", "Eāstern & Allied", "‘Eastern’–and Allied"):
            rows = cli.run(["--name", query])["results"]
            assert len(rows) == 2 and rows[0]["organisation"] == "Eastern & Allied Pty Ltd"
            assert [r["pdf_size"] for r in rows] == ["740KB", "197KB"]
        entry, = cli.run(["--name", "Hotels Bradbury Pty Limited"])["results"]
        assert entry["organisation"] == "Example Hotels (Bradbury) Pty. Limited"
        assert cli.run(["--name", "Hotels [Bradbury]"])["results"] == [entry]
        assert cli.run(["--name", "&"])["error"]["code"] == 2
    with patch.object(cli, "fetch_text", return_value=names.replace("740KB", "740&nbsp;KB")):
        assert cli.run(["--name", "Eastern"])["results"][0]["pdf_size"] == "740 KB"
    with patch.object(cli, "fetch_text", return_value=names.replace("<td>2026", "<td>bad")):
        result = cli.run([])
        assert result["meta"]["skipped_count"] == 1 and len(result["results"]) == 5
        assert result["meta"]["skipped"][0]["organisation"].startswith("Hillside")
        with redirect_stdout(StringIO()) as output:
            assert cli.main([]) == 0
            assert all(text in output.getvalue() for text in ("740KB", "skipped 1", "Hillside"))
    audit = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(audit, ensure_ascii=False))
    fixtures()
    raise SystemExit(0 if audit["ok"] else 1)
