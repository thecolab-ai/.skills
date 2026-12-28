#!/usr/bin/env python3
"""Offline delay, freshness and query checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_text", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    url = cli.URL
    alternate = url.removesuffix("/")
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (data.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--json"]) == expected, out.getvalue()

    probe(6, data.replace('</html>', '<a href="?page=2">Next</a></html>'))
    probe(6, data.replace('</html>', '<a href="/updates?state=NT&amp;page=2">Next</a></html>'))
    probe(6, data.replace('10:00 AM', '00:17 PM'))
    probe(0, data.replace('10:00 AM', '00:17 AM'))
    import re
    blank = re.sub(r"<tr><td>XYZ</td>.*?</tr>", "", data, flags=re.S)
    empty = probe(0, blank, "--postcode", "0800")
    import smoke_test
    with patch.object(smoke_test.subprocess, "run") as process, redirect_stdout(io.StringIO()):
        process.return_value.returncode = 0
        process.return_value.stdout = json.dumps(empty)
        assert smoke_test.main() == 0
    probe(6, "<!--" + blank + "-->")
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "fetch_text", return_value=blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No delays listed" in out.getvalue(), out.getvalue()
        if flags:
            answer = json.loads(out.getvalue())
            assert answer["results"] == []
            assert answer["meta"]["source_url"] and answer["meta"]["retrieved_at"]
    probe(6, blank.replace("</tbody>", "Unable to load</tbody>"))
    probe(6, data.replace("<tr><td>XYZ", "<div><td>XYZ").replace("</td></tr>", "</td></div>"))
    assert empty["results"] == [] and "listed" in empty["meta"]["warning"]
    probe(6, blank.replace('id="panel-nodelays"', 'id="panel-nodelays" style="display:none"'))
    trimmed = (Path(__file__).parents[1] / "tests/fixtures/missing-rows.html").read_text()
    # Both copies had 52 rows. The hidden no-delays panel was already present.
    trimmed = trimmed.replace("24/12/2026", "21/12/2026")
    probe(6, trimmed)
    rows = data.split("</tr>", 1)[1].split("</tbody>", 1)[0]
    sheet = trimmed.replace("</tbody>", rows + "</tbody>")
    assert probe(0, sheet)["meta"]["updated_as_printed"].endswith("18:17 PM")
    probe(6, sheet.replace("18:17 PM", "18:17 AM"))
    found = probe(0, data, "--postcode", "0800", "--state", "nt", "--suburb", "EXAMPLE")
    assert found["meta"]["total"] == 2 and "Conflicting" in found["meta"]["warning"]
    assert [r["days_delayed"] for r in found["results"]] == [1, 2]
    assert probe(0, data, "--state", "Nōrthern–Territory")["results"] == found["results"]
    variant = data.replace("<td>Example</td><td>NT</td><td>0800</td><td>1",
                           "<td>Exām’ple</td><td>NT</td><td>0800</td><td>1")
    assert all(r["conflicting_days"] for r in probe(0, variant, "--suburb", "Example")["results"])
    short = data.replace("<td>1</td>", "")
    kept = probe(0, short)
    assert kept["results"][0]["days_delayed"] == 2 and kept["meta"]["listed_rows"] == 2
    assert "Skipped 1" in kept["meta"]["warning"] and "row 1" in kept["meta"]["warning"]
    assert "Example" in kept["meta"]["warning"]
    assert kept["meta"]["skipped_count"] == 1 and len(kept["meta"]["skipped"]) == 1
    probe(6, short, "--postcode", "0801")
    probe(6, data.replace("<td>1</td>", "", 1))
    probe(6, data.replace("</tbody>", "<td>missing wrapper</td></tbody>"))
    # A merged cell can move the days value under a different column.
    for attr in ("rowspan", "colspan"):
        probe(6, data.replace("<td>NT", f'<td {attr}="2">NT', 1))
    probe(2, data, "--postcode", "800")
    probe(2, data, "--state", "UK")
    probe(2, data, "--state", "QLD")
    probe(2, data, "--suburb", "Unknown")
    probe(6, data.replace("0800", "0801", 1))
    probe(6, "")
    assert "Stale" in probe(0, data.replace("21/12", "01/12"))["meta"]["warning"]
    partial = probe(0, data.replace("<td>1</td>", "<td></td>"))
    assert len(partial["results"]) == 1 and "Skipped 1 invalid entries: row 1" in partial["meta"]["warning"]
    for before, after in (("21/12", "31/12"), ("Days Delayed", "Times"),
                          ("0800", "800"), ("<td>NT</td>", ""),
                          ("</html>", ""), ("</html>", '<a rel = "alternate next"></a></html>')):
        probe(6, data.replace(before, after))
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    raise SystemExit(main())
