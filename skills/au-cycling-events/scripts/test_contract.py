#!/usr/bin/env python3
"""Exercise paging, damaged listings, ambiguous ranges and network failures."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import CARD, fixture, page
from contract_test import audit_skill


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 1, tzinfo=tz)


def check(*args, html=page(), expected=0, failure=None):
    with patch.object(cli, "datetime", Fixed), patch.object(cli, "fetch", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def nav(current):
    items = ['<nav aria-label="Pagination">']
    for label, num in [("Previous Page", 1), ("1", 1), ("2", 2), ("Next Page", 2)]:
        if label.isdigit():
            attrs = 'aria-current="page"' if num == current else ""
            body = label
        else:
            attrs = f'aria-disabled="{str(num == current).lower()}"'
            body = f'<span>{label}</span>'
        items.append(f'<a {attrs} href="{cli.URL}/?page={num}">{body}</a>')
    return "".join(items) + "</nav>"


def check_empty():
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    filters = ["--discipline", "bmx-freestyle", "--state", "nt"]
    check(*filters, html="<link rel='next' href='?page=2'>" + empty, expected=6)
    check(*filters, html="<!--" + empty + "-->", expected=6)
    check(*filters, html=empty.replace("No results found", "Maintenance"), expected=6)
    check(*filters, "--page", "2", html=empty, expected=2)
    for suffix, code in [("?discipline=bmx-freestyle&state=nt", 0), ("?state=nt&discipline=bmx-freestyle", 0),
                         ("?state=nt", 6), ("", 6), ("?discipline=bmx-freestyle&state=tas", 6)]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL + suffix)):
            assert cli.lookup(filters).get("error", {}).get("code", 0) == code
    for flags in (["--json"], []):
        args = filters + flags
        with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_descriptions():
    for separator in ("<br>", "<br/>", "<BR />"):
        card = CARD.replace("Line one\nLine two", f"8 am{separator}10 km")
        row, = check(html=page(card))["results"]
        assert row["description"] == "8 am 10 km"


def check_calendar_filters():
    def selected(source, field, value):
        return source.replace(f'id="{field}"><option value=""', f'id="{field}"><option value="{value}"')

    args = ["--state", "“Tāsmānīa”", "--discipline", "Para–Cycling",
            "--type", "Come and Try", "--level", "JUNIOR"]
    query = "discipline=para-cycling&state=tas&type=come-and-try&level=junior"
    links = nav(1).replace('page=1"', f'page=1&{query}"').replace('page=2"', f'page=2&{query}"')
    source = page(state="tas", nav=links)
    for field, value in (("discipline", "para-cycling"), ("type", "come-and-try"), ("level", "junior")):
        source = selected(source, field, value)
    result = check(*args, html=source)
    assert result["meta"]["source_url"] == cli.URL + "/?" + query and result["meta"]["next_page"] == 2
    assert result["results"][0]["description"] == "Line one Line two"
    actual = source.replace('class="text-secondary"', 'class="text-secondary mt-1 line-clamp-2"')
    with patch.object(cli, "fetch", return_value=actual), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
    assert "Line one Line two" in out.getvalue()
    recreation = selected(page(), "type", "recreation-participation")
    assert check("--type", "Recreation/ Participation", html=recreation)["meta"]["returned"] == 1
    para = selected(page(CARD.replace("Para Cycling", "Para–Cycling")), "discipline", "para-cycling")
    assert check("--discipline", "Para Cycling", html=para)["meta"]["returned"] == 1
    assert check("--state", "TAS", html=page(state="tas"))["meta"]["filters"] == {"state": "tas"}
    for field in ("level", "type"):
        check("--" + field, "bogus", expected=2)
    check(*args, html=source.replace('value="junior"', 'value=""'), expected=6)
    check(*args, html=source.replace("&type=come-and-try", ""), expected=6)
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    empty = empty.replace('value="bmx-freestyle"', 'value=""').replace('value="nt"', 'value="new-zealand-"')
    for name in ("NZ", "New Zealand", "new-zealand-"):
        assert check("--state", name, html=empty)["meta"]["filters"]["state"] == "new-zealand-"
    check("--state", "NZ", "--type", "Schools", html=empty, expected=6)
    no_description = CARD.replace('<p class="text-secondary">Line one\nLine two</p>', "")
    assert check(html=page(no_description))["results"][0]["description"] is None


if __name__ == "__main__":
    check_descriptions()
    check_calendar_filters()
    check_empty()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    assert check("--state", "tas", html=page(state="tas"))["meta"]["total"] == 1
    first = check(html=page(nav=nav(1)))["meta"]
    assert first["next_page"] == 2 and not first["paging_complete"] and first["total"] is None
    assert check("--page", "2", html=page(nav=nav(2)))["meta"]["paging_complete"]
    check("--page", "2", html=page(nav=nav(1)), expected=6)
    check("--state", "tas", expected=6)
    for args in [("--state", "unknown"), ("--discipline", "walk"), ("--page", "0")]:
        check(*args, expected=2)
    for bad in ["", page(""), page()[:-10], page().replace("</li></ul><div", "</ul><div"),
                page().replace("Upcoming", "Past"), page().replace("uppercase", "area"),
                page(nav=nav(1).replace("Next Page", "More"))]:
        check(html=bad, expected=6)
    for bad in [CARD.replace("Example", "\ufffd"), CARD.replace("<li ", '<li style="text-decoration:line-through" '),
                CARD.replace("<h3>", "<h4>")]:
        meta = check(html=page(bad + CARD))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        assert meta["skipped"][0]["event_url"] == cli.URL + "/example"
    for label in ["Jan 16, 2029 – Jan 17, 2028", "Feb 30, 2029", "TBC", "Feb 2, 2024"]:
        d = check(html=page(CARD.replace("Feb 26 – Mar 1, 2029", label)))
        assert d["meta"]["partial"] and d["results"][0]["warnings"]
        if "2024" not in label:
            assert d["results"][0]["start_date"] is None
    for odd in [CARD.replace(">tas<", "><"), CARD.replace("•<!-- --> <!-- -->Road<!-- -->, <!-- -->Para Cycling", "")]:
        d = check(html=page(odd))
        assert d["meta"]["partial"] and d["meta"]["returned"] == 1
    assert cli.dates("Dec 31, 2027 – Jan 2, 2028")[1].year == 2028
    assert cli.dates("Jan 2 – 4, 2029")[1].day == 4
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
