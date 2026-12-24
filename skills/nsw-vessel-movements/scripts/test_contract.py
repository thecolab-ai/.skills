#!/usr/bin/env python3
"""Exercise the CLI against incomplete, stale and unavailable boards."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SOURCE, check_fixture, fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=fixture(), expected=0, port="newcastle"):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([port, *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    page, body = fixture().split("<tbody>")
    blank = page + "<tbody>" + body[body.index("</tbody>"):] + "\n  "
    for inside in ("</tr>", "Board unavailable", "Changed board", "<p>Unable to load movements.</p>"):
        invoke(page=blank.replace("<tbody>", "<tbody>" + inside), expected=6)
    for after in ("<a rel='next' href='?page=1'>More</a>", '<a href="?page=1">Next</a>', "<p>Service unavailable</p>"):
        invoke(page=blank.replace("</table>", "</table>" + after), expected=6)
    empty = invoke(page=blank)
    assert empty["results"] == [] and empty["meta"]["board_total"] == 0
    assert "No movements listed" in empty["meta"]["notice"]
    data = invoke("--move", "shift", "--date", "tomorrow")
    assert data["meta"]["board_total"] == 3 and data["meta"]["returned"] == 1
    assert data["meta"]["paging_complete"] and data["meta"]["updated_at"] is None
    assert data["results"][0]["vessel"] == "Trial One"
    assert invoke("--date", "today")["results"][0]["in_port"] == "Yes"
    assert len(invoke("--vessel", "sAMpLe")["results"]) == 2
    assert invoke("--date", "2027-01-05")["results"][0]["movement"] == "Arrival"
    botany = fixture().replace(SOURCE, cli.url("botany"))
    invoke(port="botany", page=botany, expected=6)
    note = "arrival times are at Botany Pilot Boarding Ground"
    assert "duplicate" in invoke(port="botany", page=botany.replace("<table", note + "<table"))["meta"]["notice"]
    for port, message in (("botany", "Pilot Boarding Ground"), ("eden", "withhold"), ("yamba", "duplicate")):
        page = fixture().replace(SOURCE, cli.url(port)).replace("<table", note + "<table")
        expected_notice = invoke(port=port, page=page)["meta"]["notice"]
        with patch.object(cli, "datetime", Clock), patch.object(
                cli.nzfetch, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
            assert cli.main([port]) == 0
        assert message in expected_notice and expected_notice in out.getvalue(), port
    invoke(port="unknown", expected=2)
    for pair in (("--date", "2026-02-29"), ("--move", "sailing"), ("--vessel", " "), ("--vessel", "missing")):
        invoke(*pair, expected=2)
    for old, new in (("Wed 23", "Tue 22"), ("23:30", "02:30")):
        data = invoke(page=fixture().replace(old, new))
        assert "six hours" in data["meta"]["notice"] and len(data["results"]) == 3
    for old, new in (("Wed 23", "Mon 23"), ("Tue 5", "Tue 19"),
                     ("09:00", "25:00"), ("Vessel type", "Cargo"), (SOURCE, cli.url("eden")),
                     ("</table>", ""), ("</td>", ""), ("</html>", ""), ("Shift", "Moved"),
                     ("Trial One", ""), ("</html>", '<a rel="next">Next</a></html>'),
                     ("</html>", "<a class='next' href='?page=1'>&gt;</a></html>")):
        invoke(page=fixture().replace(old, new), expected=6)
    invoke(page="", expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    main()
