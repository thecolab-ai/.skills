#!/usr/bin/env python3
"""Offline tests for the Aqwest financial year and rate tables."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import F, PAGE, ROOT, fixtures


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2027, 6, 30, 23, 59, tzinfo=tz)


def check(code, *args, page=PAGE, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not data["results"] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    assert check(0)["meta"]["paging_complete"]
    for charge, count in (("consumption", 3), ("supply", 3), ("fire", 1)):
        assert check(0, "--charge", charge)["meta"]["returned"] == count
    check(2, "--charge", "unknown")
    check(2, "--page", "2")
    for old, new in [("2026/2027", "2025/2026"), ("2026/2027", "2027/2028"), ("<body>", "<body hidden>"),
                     ("GST free", "Incl GST"), ("<tbody>", "<tbody hidden>"), ("</html>", ""),
                     ("<article>", "<article style='display:none'>"), ("<table", "<!--<table"),
                     ("<head>", '<head><link rel="next">'), ("Fire service", "Other"),
                     ("<td>", '<td rowspan=" 2">'), ("<table", "<table hidden"), ("</table>", "")]:
        check(6, page=PAGE.replace(old, new))
    for value in ("", "TBC", "<del>$22.00</del>", "$2,20.00", "$22.00 per KL"):
        m = check(0, page=PAGE.replace("$22.00", value))["meta"]
        assert m["partial"] and m["verified"] == 6 and m["skipped"] == ["Supply charges row 1"]
    middle = "<tr><td>Consumption - residential (11-20KL)</td><td>$0.15 per KL</td></tr>"
    bands = PAGE.replace("over 10KL", "over 20KL").replace(
        "<tr><td>Consumption - residential (over", middle + "<tr><td>Consumption - residential (over")
    assert not check(0, page=bands)["meta"]["partial"]
    for change in ("", "10-20KL", "11-21KL", "21-20KL", "12-20KL"):
        changed = bands.replace(middle, "") if not change else bands.replace("11-20KL", change)
        result = check(0, page=changed)
        assert result["meta"]["partial"] and result["meta"]["band_warnings"]
        assert any(row["charge"] == "$87.99" for row in result["results"])
        if change in ("10-20KL", "11-21KL", "21-20KL"):
            assert all(row["charge"] != "$0.15 per KL" for row in result["results"])
    for changed in (bands.replace("0-10KL", "1-10KL"), bands.replace("over 20KL", "21-30KL")):
        assert check(0, page=changed)["meta"]["band_warnings"]
    dup = F["sections"][2][1]
    assert check(0, page=PAGE.replace(dup, dup * 2))["meta"]["verified"] == 6
    check(6, "--charge", "fire", page=PAGE.replace("$87.99", ""))
    check(6, page="")
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    print(json.dumps(report))


if __name__ == "__main__":
    import re
    page = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    check(6, page=page)
    check(6, final=cli.URL + "/archive")
    check(0, final=cli.URL + "/")
    mixed = PAGE.replace(F["sections"][2][1], "")
    partial = check(0, page=mixed)
    assert partial["meta"]["partial"] and partial["meta"]["empty_tables"] == ["Fire service supply charges"]
    assert len(partial["results"]) == 6
    assert len(check(0, "--charge", "supply", page=mixed)["results"]) == 3
    check(6, page=mixed.replace("<tbody></tbody>", "<tbody>Unavailable</tbody>"))
    check(6, "--charge", "fire", page=mixed)
    main()
