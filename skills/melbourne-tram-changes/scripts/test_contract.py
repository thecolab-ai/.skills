#!/usr/bin/env python3
"""Offline route, date and source failure checks."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture


def invoke(code=0, args=(), page=SAMPLE, error=None, final=cli.URL):
    out = io.StringIO()
    reply = page.encode(), "text/html", final
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=error), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def filters():
    for day in ("2026-12-31", "2027-01-01"):
        data = invoke(args=["--route", " Route 6 ", "--on", day])
        assert data["meta"]["route"] == "6" and data["meta"]["on"] == day
        assert data["results"] == invoke()["results"][:1] and "spans" in data["meta"]["note"]
    first = invoke(args=["--route", "Tram 86", "--on", "2026-12-01"])
    assert first["results"] == invoke()["results"][1:] and first["meta"]["latest_data"] == "2027-01-01"
    suffix = invoke(args=["--route", "86a"], page=SAMPLE.replace(">86<", ">86A<"))
    assert suffix["results"][1]["routes"][0] == "86A"
    text = SAMPLE.replace("Example &amp; Main", "St Kilda").replace("Example works", "New Year's Eve")
    for search in ("“St–Kīlda”", "New Year’s Eve", "new years"):
        data = invoke(args=["--search", search, "--route", "86", "--on", "2026-12-01"], page=text)
        assert data["meta"]["search"] == search
        row, = data["results"]
        assert row["area"] == "St Kilda" and row["information"] == "New Year's Eve"
    miss = invoke(args=["--route", "6", "--on", "2026-12-01"])
    assert not miss["results"] and "published tables" in miss["meta"]["note"]
    for args in (["--search", " ’ "], ["--on", "2026-02-29"], ["--on", "20261201"],
                 ["--on", "2027-02-10"], ["--route", "Route 6 or 86"]):
        invoke(2, args)
    mixed = SAMPLE.replace("Tuesday", "Monday")
    for args in (["--search", "works"], ["--on", "2026-12-01"], ["--route", "109"]):
        m = invoke(6, args, page=mixed)["meta"]
        assert m["skipped_count"] == 1 and "Example & Main" in m["skipped"][0]
    with patch.object(cli, "read_page", return_value=mixed), redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--search", "works"]) == 6
    assert "Skipped December 2026 row 2 (Example & Main)" in err.getvalue()
    invoke(6, page=SAMPLE.replace("</tbody>", "Unable to load</tbody>"))


def trailing_detail_url():
    source = (Path(__file__).resolve().parents[1] / "tests/fixtures/routes-48-109.html").read_text()
    page = SAMPLE.replace("</tbody>", source + "</tbody>")
    for route in ("48", "109"):
        row, = invoke(args=["--route", route, "--on", "2026-12-29"], page=page)["results"]
        assert row["routes"] == ["48", "109"] and row["start_date"] == "2026-12-29"
        assert row["detail_url"] == cli.BASE + "/service-changes/Route-48/109-disruption-Tuesday-29-December"
    invoke(6, args=["--route", "48", "--on", "2026-12-29"],
           page=page.replace('/service-changes/Route-48/', '//example.org/Route-48/'))


def table_layout():
    bare = SAMPLE.replace("<tbody>", "").replace("</tbody>", "")
    grouped = SAMPLE.replace("<tbody>", "<thead>").replace("</tr>", "</tr></thead><tbody>", 1)
    invoke(6, page=SAMPLE.replace("<tbody>", "<tbody hidden>"))
    commented = SAMPLE.replace("Example works</td>", "Example works</td><!-- end -->")
    for page in (bare, grouped, commented):
        assert invoke(page=page)["results"] == invoke()["results"]
        invoke(6, page=page.replace("</table>", "Unable to load</table>"))


def pagination():
    for link in ('<a rel = "next" href="?page=2">More</a>',
                 '<link rel="alternate Next" href="/2">', '<a rel=next href="/2">More</a>'):
        invoke(6, page=SAMPLE.replace("</html>", link + "</html>"))


def odd_rows():
    for page in (SAMPLE.replace("<tr >", "<tr hidden>"),
                 SAMPLE.replace("<tr >", '<tr aria-hidden="true">'),
                 SAMPLE.replace("Example works</td>", "Example works</td>Cancelled")):
        data = invoke(page=page)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"] == invoke()["results"][:1]
        invoke(6, ["--search", "works"], page=page)


def check():
    fixture()
    filters()
    trailing_detail_url()
    table_layout()
    pagination()
    odd_rows()
    invoke(6, final=cli.BASE)
    invoke(final=cli.URL + "/")
    assert cli.parse(SAMPLE, None, {}, "2027-01-02")["meta"]["all_dates_past"]
    assert invoke(args=["--route", "6"])["meta"]["returned"] == 1
    assert invoke(args=["--route", "109"])["meta"]["returned"] == 2
    assert invoke(args=["--route", "6"], page=SAMPLE.replace("All Trams", "86"))["results"] == []
    for arg in ("999", "6 or 86", ""):
        invoke(2, ["--route", arg])
    for page in ("", SAMPLE[:-15], SAMPLE.replace("Time", "Service"), SAMPLE.replace("</tr>", ""),
                 SAMPLE.replace("December", "Never")):
        invoke(6, page=page)
    for old, new in (("Tuesday", "Monday"), ("<td></td>", ""), ("All Trams", "unknown"),
                     ("Example works", ""), ("/service-changes/example", "//invalid.example")):
        m = invoke(page=SAMPLE.replace(old, new))["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 1
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    import re
    blank = re.sub(r"<tr [^>]*>.*?</tr>", "", SAMPLE, flags=re.S)
    invoke(6, page="<!--" + SAMPLE + "-->")
    zero = invoke(page=blank)
    assert zero["results"] == [] and "No notices listed" in zero["meta"]["note"]
    with patch.object(cli, "run", return_value=zero), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "Disruptions unknown" in out.getvalue()
    invoke(6, page=blank.replace("<table", "<p>Failed to load notices</p><table"))
    second = blank[blank.index("<h2>"):].replace("December 2026", "January 2027")
    mixed = SAMPLE.replace("</html>", second)
    data = invoke(page=mixed)
    assert data["results"] == invoke()["results"]
    assert data["meta"]["partial"] and data["meta"]["total"] == 2
    assert "January 2027" in data["meta"]["note"]
    invoke(6, ["--route", "6"], page=mixed.replace("All Trams", "86"))
    invoke(6, page=mixed.replace("</tbody>", "Unable to load</tbody>"))
    invoke(6, page=SAMPLE.replace("</html>", "<a rel='next'>Next</a></html>"))
    invoke(6, page=SAMPLE.replace("</html>", blank[blank.index("<h2>"):]))
    invoke(6, page=blank.replace("</tbody>", "Unable to load</tbody>"))
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
