#!/usr/bin/env python3
"""Test seasonal tables, fare flags and failures offline."""
import io
import re
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli, "fetch_page", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and fetch.call_count == len(pages)
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        return data


def checks():
    times, fares = fixture()
    with patch.object(cli, "PORTS", {"auckland": 2, "waiheke": 2}), patch.object(cli, "datetime") as clock:
        clock.now.return_value.year = 2026
        args = ["times", "--from", "waiheke", "--day", "saturday"]
        result = check([times], 0, *args)
        assert result["meta"]["total"] == 2 and result["meta"]["paging_complete"]
        other_day = times.replace("12:30 AM", "<del>12:30 AM</del>", 1)
        saturday = check([other_day], 0, *args)
        assert saturday["results"] == result["results"] and not saturday["meta"]["partial"]
        thursday = check([other_day], 0, "times", "--from", "waiheke", "--day", "Thursday")
        assert thursday["meta"]["skipped_count"] == 1 and thursday["meta"]["total"] == 1
        assert result["meta"]["latest_data"] is None and "midnight" in result["meta"]["warnings"][-1]
        assert result["results"][1]["time"] == "12:30 AM"
        blank = times.replace("6:00 AM", "4:15 PM").replace("<td>-</td>", "<td></td>", 1)
        tue = check([blank], 0, "times", "--from", "auckland", "--day", "tue-wed")
        assert "Empty timetable" in tue["meta"]["warnings"][-1] and tue["meta"]["total"] == 1
        location = '<div class="above-header-location"><img><span>Pier 1, Auckland</span></div>'
        hidden = location.replace("<span>", "<span hidden>")
        assert check([hidden + times], 0, *args)["meta"]["auckland_terminal"] is None
        for day in ("Fri", "Thursday", "Thu–Fri", "Thurs & Fri"):
            result = check([location + times], 0, "times", "--from", "“Wāiheke”", "--day", day)
            assert result["meta"]["auckland_terminal"] == "Pier 1, Auckland"
            assert result["results"][0]["day_group"] == "Thurs & Fri"
        assert check([times], 0, "times", "--from", "Auckland", "--day", "public holiday")["meta"]["total"] == 1
        for broken in (blank.replace("4:15 PM", "5:15 PM"), times.replace("<td>-</td>", "", 1)):
            data = check([broken], 0, "times", "--from", "Auckland", "--day", "Tuesday")
            assert data["meta"]["skipped_count"] == 1 and "Auckland Tues & Wed row 1" in data["meta"]["skipped"][0]
            assert data["results"][0]["time"] == "7:00 PM"
            assert not check([broken], 0, *args)["meta"]["partial"]
        for value in ("13:45 AM", "4:00 PM", "<del>12:30 AM</del>"):
            result = check([times.replace("12:30 AM", value)], 0, *args)
            assert result["meta"]["partial"] and "Waiheke Saturday row 2" in result["meta"]["skipped"][0]
            assert [r["time"] for r in result["results"]] == ["4:00 PM"]
        with patch.object(cli, "fetch_page", return_value=location + times.replace("12:30 AM", "TBC")), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert "Pier 1, Auckland" in out.getvalue() and "Skipped 1 Waiheke" in out.getvalue()
        for bad in ("", times[:-20], times.replace("2026_27", "2026_28"),
                    times.replace("Monday", "Today"), times.replace("Auckland", "Waiheke"),
                    times.replace("</html>", '<a rel="next">Next</a></html>')):
            check([bad], 6, *args)
        clock.now.return_value.year = 2028
        assert "Past season" in str(check([times], 0, *args)["meta"]["warnings"])
    with patch.object(cli, "FARES", [(h, n) for (h, _), n in zip(cli.FARES, [2, 1, 1])]):
        result = check([fares], 0, "fares", "tést")
        assert result["results"][0]["prices"] == {"One Way": None, "Round Trip": "$0"}
        labels = fares.replace("Test**", "SuperGold**").replace("Adult", "Child (5-15 yrs)").replace("Example</td>", "Adult</td>")
        child = fares.replace("Example</td>", "Child (5-15 YRS)</td>")
        for query in ("Child monthly pass", "Monthly pass child"):
            matches = check([child], 0, "fares", query)["results"]
            assert len(matches) == 1 and matches[0]["prices"] == {"Total": "$30"}
        for marker, expected in (("**", "SuperGold**"), ("(", "Child (5-15 yrs)")):
            assert [r["ticket"] for r in check([labels], 0, "fares", marker)["results"]] == [expected]
        for query, name in (("“Super Gold”", "SuperGold**"), ("Child 5–15", "Child (5-15 yrs)"),
                            ("adult monthly pass", "Adult"), ("Monthly pass adult", "Adult")):
            data = check([labels], 0, "fares", query)
            assert [r["ticket"] for r in data["results"]] == [name]
        for old, new, ticket in (("$3</td>", "TBC</td>", "Adult"), ("Walk Up", "", "Test"),
                                 ("$3</td>", "<del>$3</del></td>", "Adult")):
            broken = fares.replace(old, new)
            meta = check([broken], 0, "fares")["meta"]
            assert meta["partial"] and meta["total"] == 3 and meta["listed"] == 4
            assert meta["skipped_count"] == 1 and "Ticket Type row" in meta["skipped"][0]
            check([broken], 6, "fares", ticket)
        for bad in (fares.replace("One Way", "Single"), fares.replace("SuperGold", ""), fares + fares,
                    "<!--" + fares + "-->"):
            check([bad], 6, "fares")
        check([fares.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>')], 6, "fares")
        check([fares], 2, "fares", "missing")
    check([], 2, "fares", " (*) ")
    check([], 2, "times", "--from", "mars", "--day", "monday")
    check([], 2, "times", "--from", "auckland", "--day", "today")
    check([cli.nzfetch.Blocked("403")], 4, "fares")
    check([cli.nzfetch.FetchError("timeout")], 5, "fares")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([limited], 4, "fares")["error"]["retry_after"] == "120"


def check_empty_listing():
    times, fares = fixture()
    with patch.object(cli, "PORTS", {"auckland": 2, "waiheke": 2}):
        for bad in (re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", times, flags=re.S),
                    times.replace("12:30 AM", "-").replace("4:00 PM", "-")):
            check([bad], 6, "times", "--from", "waiheke", "--day", "saturday")
    with patch.object(cli, "FARES", [(h, n) for (h, _), n in zip(cli.FARES, [2, 1, 1])]):
        for count in (1, 3):
            check([re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", fares, count=count, flags=re.S)], 6, "fares")


def check_redirects():
    url, sample = cli.BASE + "timetable/", fixture()[0]
    body = sample.encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", canonical)):
        assert cli.fetch_page(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", url + "/archive")):
        try:
            cli.fetch_page(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["departures", "season", "ticket conditions", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
