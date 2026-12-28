#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from datetime import datetime
    from unittest.mock import patch
    import cli
    sample = (Path(__file__).parents[1] / "tests/fixtures/list.html").read_text()
    def reply(page, final=cli.URL):
        return page.encode(), "text/html", final

    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(sample)) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2027, 3, 16)
        assert smoke_test.run("--council", "orange", "--meeting", " ’ ")[0] == 2
        assert "90 days" in smoke_test.run("--council", "orange")[1]["meta"]["warning"]
        fetch.return_value = reply(sample, cli.URL.rstrip("/"))
        assert smoke_test.run("--council", "orange")[0] == 0
        fetch.return_value = reply(sample, cli.URL + "archive")
        assert smoke_test.run("--council", "orange")[0] == 6
        blank = sample.split("</tr>")[0] + "</tr></table></html>"
        fetch.return_value = reply(blank)
        code, data = smoke_test.run("--council", "orange")
        assert code == 0 and not data["results"] and "No meetings listed" in data["meta"]["warning"]
        assert data["meta"]["latest_data"] is None
        for bad in (blank.replace("Meeting", "Unknown"), blank.replace("</table>", "Unavailable</table>"),
                    blank.replace("</html>", "<p>Service unavailable</p></html>"),
                    blank.replace("</html>", '<a rel="next"></a></html>'),
                    sample.replace("MenuItem", "Changed").replace("AltItem", "Changed")):
            fetch.return_value = reply(bad)
            assert smoke_test.run("--council", "orange")[0] == 6
        fetch.return_value = reply(sample.replace("15 Dec 2026", "15 Dec 2025"))
        meta = smoke_test.run("--council", "orange")[1]["meta"]
        assert meta["skipped_count"] == 1 and "15 Dec 2025" in meta["skipped"][0] and "Council" in meta["skipped"][0]
        for label, term in (("Planning &amp; Development", "Planning and Development"),
                            ("Finance and Governance", "“Finānce & Governance”")):
            fetch.return_value = reply(sample.replace(">Council<", f">{label}<"))
            code, data = smoke_test.run("--council", "orange", "--meeting", term)
            assert code == 0 and data["meta"]["returned"] == 2
        fetch.return_value = reply(sample.replace(">Council<", ">Land Management<"))
        assert smoke_test.run("--council", "orange", "--meeting", "&")[0] == 2
        fetch.return_value = reply(sample.replace(">Council<", ">Scheduled Maintenance Committee<"))
        assert smoke_test.run("--council", "orange", "--meeting", "Maintenance")[0] == 0
        for bad in (sample.replace(">Meeting<", ">Venue<"),
                    sample.replace(">Council<", ">Service unavailable<"),
                    sample + '<a href="other" rel="nofollow next">Next</a>',
                    sample.replace("</html>", "<p>Service unavailable</p></html>")):
            fetch.return_value = reply(bad)
            assert smoke_test.run("--council", "orange", "--meeting", "missing")[0] == 6
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("meeting_papers_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
