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
    with patch.object(cli, "datetime", Fixed), patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=failure):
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


if __name__ == "__main__":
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
    empty = page().split('<ul class="divide-secondary')[0] + "<p>No results found</p></div></main></html>"
    check(html=empty, expected=2)
    for bad in ["", page(""), page()[:-10], page().replace("</li></ul><div", "</ul><div"),
                page().replace("Upcoming", "Past"), page().replace("uppercase", "area"),
                page(nav=nav(1).replace("Next Page", "More"))]:
        check(html=bad, expected=6)
    for bad in [CARD.replace("Example", "\ufffd"), CARD.replace("<li ", '<li style="text-decoration:line-through" '),
                CARD.replace("<h3>", "<h4>")]:
        meta = check(html=page(bad + CARD))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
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
