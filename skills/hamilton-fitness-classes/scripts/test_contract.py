#!/usr/bin/env python3
"""Offline timetable shape, filter and failure checks."""
from unittest.mock import patch

import cli
from smoke_test import BODY, ROOT, fixtures
from contract_test import run_contract_test


def check(code, body=BODY, *args, final=cli.URL):
    reply = (body.encode(), "text/html", final) if isinstance(body, str) else body
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        result = cli.lookup([*args, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == []
    return result


def checks():
    fixtures()
    full = check(0)
    assert full["meta"]["total"] == 4 and not full["meta"]["partial"]
    assert full["meta"]["effective_date"] is None
    wrapped = BODY.replace("<tr><th>", "<thead><tr><th>").replace(
        "</th></tr>", "</th></tr></thead><tbody>").replace("</table>", "</tbody></table>")
    assert check(0, wrapped)["results"] == full["results"]
    check(6, wrapped.replace("</tbody>", "unavailable</tbody>"))
    assert check(0, BODY, "--day", "tuesday")["results"] == full["results"][2:]
    assert check(0, BODY, "--class-name", "test b")["results"] == full["results"][-1:]
    assert check(0, BODY, "--day", "“Tūe.”")["results"] == full["results"][2:]
    assert not check(0, BODY, "--day", "Sun")["results"]
    described = BODY.replace("Test &amp; Move - 25 mins</h3>", 'Tēst and Move - 25 mins</h3>'
                            '<div class="gym-class__content"><p>Studio &amp; mat.</p></div>').replace(
        "(Pool A)</h3>", '(Pool A)</h3><div class="gym-class__content"><b>Water confidence required.</b></div>')
    matches = check(0, described, "--class-name", "“Test–and Move”")
    assert matches["results"] == full["results"][:2]
    assert matches["meta"]["class_descriptions"] == {"Test & Move": "Studio & mat."}
    assert check(0, described, "--day", "Tue")["meta"]["class_descriptions"] == {
        "Test A": "Water confidence required."}
    assert not check(0, described.replace("Studio", "Stu�io"), "--day", "Mon")["meta"]["class_descriptions"]
    mixed = BODY.replace('timetable__label yellow', "changed")
    partial = check(0, mixed, "--day", "Tuesday")
    assert partial["results"] == full["results"][2:3]
    assert partial["meta"]["skipped"] == ["Aqua Class Tuesday 3:15pm"]
    assert check(0, BODY.replace("<br>", ""), "--day", "Tue")["results"] == full["results"][2:]
    check(6, mixed, "--class-name", "Test B")
    check(6, BODY.replace("</table>", "unavailable</table>"), "--day", "Sunday")
    # A new column or a stray label cannot be silently ignored as a free day.
    check(6, BODY.replace("</tr>", '<th class="extra">Sunday</th></tr>', 1), "--day", "Sun")
    stray = BODY.replace("7:15am</td>", '7:15am</td><span class="timetable__label ">Test B</span>')
    check(6, stray, "--class-name", "Test B", "--day", "Mon")
    assert check(0, stray)["meta"]["skipped"] == ["Group Fitness row 1"]
    assert check(0, BODY, "--day", "Monday", "--class-name", "Test A")["meta"]["match"].startswith("no match")
    for args in (("--class-name", ""), ("--class-name", "Test"), ("--day", "yesterday"), ("--page", "2")):
        check(2, BODY, *args)
    for old, new in (("Monday", "Friday"), ("</tr>", ""), ("<td>", '<td colspan="2">'),
                     ("</html>", ""), ("<html>", '<a rel="next">'), ("group-fitness", "prices")):
        check(6, BODY.replace(old, new, 1))
    for old, new in (("7:15am", "13:45pm"), ("timetable__label", "other"), ("<td>&nbsp;</td>", "")):
        partial = check(0, BODY.replace(old, new, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == full["results"][1:]
    modes = BODY.replace("Test &amp; Move", "Reformer Pilates").replace(
        "25 mins</h3>", "25 mins</h3><div><p>Instructor‑led sessions (25 minutes) have guidance, "
        "while on‑demand sessions (35 minutes) are unstaffed.</p></div>")
    pilates = check(0, modes, "--class-name", "Reformer Pilates")
    assert len(pilates["results"]) == 2 and not pilates["meta"]["partial"]
    for row in pilates["results"]:
        assert row["duration_minutes"] is None and row["session_mode"] is None
        assert row["heading_duration_minutes"] == 25
        assert row["mode_duration_minutes"] == {"instructor_led": 25, "on_demand": 35}
        assert row["on_demand_unstaffed"] is True
    broken = check(0, modes.replace("35 minutes", "?"))
    assert broken["meta"]["partial"] and broken["results"][0]["duration_minutes"] is None
    assert broken["results"][0]["mode_duration_minutes"]["on_demand"] is None
    damaged = check(0, BODY.replace(">Test B</span>", ">Te�t B</span>"))
    assert damaged["meta"]["partial"] and damaged["meta"]["skipped"] == ["Aqua Class Tuesday 3:15pm"]
    assert damaged["results"] == full["results"][:-1]
    changed = check(0, BODY.replace("35 mins", "?").replace(">Pool B</span>", ">Po�l B</span>"))
    assert changed["meta"]["partial"] and len(changed["meta"]["incomplete_details"]) == 2
    assert changed["results"][2]["duration_minutes"] is None and changed["results"][3]["pool"] is None
    check(6, "")
    check(4, cli.nzfetch.Blocked("403"))
    assert check(4, cli.nzfetch.RateLimited("429", retry_after="50"))["error"]["retry_after"] == "50"
    check(5, cli.nzfetch.FetchError("timeout"))


def check_empty():
    import re
    pattern = r"<tr><td.*?</tr>"
    empty = re.sub(pattern, "", BODY, flags=re.S)
    for args in ((), ("--class-name", "Test A")):
        zero = check(0, empty, *args)
        assert not zero["results"] and "No classes listed" in zero["meta"]["warning"]
    check(6, empty.replace("<table", "Service unavailable<table"))
    check(6, "<!--" + empty + "-->")
    start = BODY.index('<section class="row timetable" id="aqua-class"')
    damaged = BODY[:start] + BODY[start:].replace("timetable__label", "changed")
    partial = check(0, damaged)
    assert partial["meta"]["skipped"] and partial["results"] == check(0)["results"][:2]
    check(6, damaged, "--class-name", "Test A")
    sunday = (ROOT / "tests/fixtures/sunday.html").read_text(encoding="utf-8")
    check(6, sunday, "--day", "Sunday", final="https://www.hamiltonpools.co.nz/")
    check(6, sunday.replace("</html>", "<link rel = next href='/more'></html>"), "--day", "Sunday")
    check(6, sunday, "--day", "Sunday", final=cli.URL + "?page=2")
    result = check(0, sunday, "--day", "Sunday", final=cli.URL + "/")
    assert result["results"] == [] and result["meta"]["match"] == "no match in published timetable"
    assert result["meta"]["total"] == 9 and not result["meta"]["partial"]
    mixed = BODY[:start] + re.sub(pattern, "", BODY[start:], flags=re.S)
    data = check(0, mixed)
    assert data["results"] == check(0)["results"][:2]
    assert data["meta"]["partial"] and "Aqua Class" in data["meta"]["warning"]
    assert len(check(0, mixed, "--day", "Monday")["results"]) == 1
    check(6, mixed, "--class-name", "Test A")
    check(6, mixed.replace("</table>", "unavailable</table>"))
    check(6, mixed, "--day", "Sunday")
    check(6, empty.replace("</table>", "unavailable</table>"))
    check(6, BODY.replace("7:15am", "13:45pm"), "--day", "Monday")


if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    checks()
    raise SystemExit(run_contract_test(ROOT))
