#!/usr/bin/env python3
"""Exercise NASC directory contact discrepancies offline."""
from datetime import datetime
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixture
from contract_test import audit_skill


def check(code=0, args=(), page=PAGE, final=cli.URL):
    reply = (page.encode(), "", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.run([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert not data["results"]
    return data


def tests():
    fixture()
    data = check(args=["--search", "kaka"])
    assert data["meta"]["returned"] == 1 and not data["meta"]["partial"]
    assert data["results"][0]["matched_fields"] == ["provider"]
    page = PAGE.replace("Test Street", "Mt Example Road")
    data = check(args=["--search", "Ēxample"], page=page)
    area, street = data["results"]
    assert area["matched_fields"] == ["area", "provider", "addresses"]
    assert street["area"] == "Sample, Northland" and street["matched_fields"] == ["addresses"]
    url = "https://example.org/services/"
    linked = PAGE.replace("<p>Address: Test", f'<p>Website: <a href="{url}">Provider<svg aria-hidden="true"></svg></a></p><p>Address: Test')
    first, second = check(page=linked)["results"]
    assert first["website"] == url and not first["issues"] and second["website"] is None
    withdrawn = linked.replace('<a href="https:', '<!-- <a href="https:').replace('</svg></a>', '</svg></a> -->')
    assert check(page=withdrawn)["results"][0]["website"] is None
    wrapped = linked.replace("<p>Website:", "<div hidden><p>Website:").replace("</a></p>", "</a></p></div>")
    for changed in (wrapped, linked.replace(">Provider<svg", "><svg")):
        row = check(page=changed)["results"][0]
        assert row["website"] is None and row["issues"] == ["Direct website link unavailable"]
        assert row["addresses"] == first["addresses"]
    for rel in ('rel=next', 'REL="alternate NEXT"'):
        check(6, page=PAGE.replace("</html>", f'<link {rel} href="/directory/2"></html>'))
    check(page=PAGE.replace("</html>", '<!-- <link rel="next" href="?page=2"> --></html>'))
    for changed in (linked.replace(url, url + "?redirect=private"), linked.replace(url, "javascript:void(0)"),
                    linked.replace("Website:", "Website: <del>").replace("</svg></a>", "</svg></a></del>")):
        data = check(page=changed)
        assert data["meta"]["partial"] and data["results"][0]["website"] is None
        assert "private" not in json.dumps(data)
        assert data["results"][0]["displayed_phone"] == first["displayed_phone"]
    import io
    from contextlib import redirect_stdout
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(linked.encode(), "", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--search", "Test Street"]) == 0
    assert "Matched addresses" in out.getvalue() and url in out.getvalue()
    assert check(args=["--island", "south", "--search", "West"])["meta"]["returned"] == 1
    for args in (["--search", "missing"], ["--search", " "], ["--page", "2"], ["--island", "east"]):
        check(2, args)
    check(6, page="")
    for old, new in (("south-island-services", "other"), ("</html>", ""), ("2026-02", "2026-03"),
                     ("</html>", '<link rel="next"></html>'), ("prev-next-links", "other")):
        check(6, page=PAGE.replace(old, new, 1))
    assert check(page=PAGE.replace("2026", "2024"))["meta"]["update_over_year_old"]
    for value in ("Sample, Northland", "Test Organisation – Kākā"):
        withdrawn = PAGE.replace(value, "<del>" + value + "</del>")
        data = check(page=withdrawn)
        assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
        assert data["results"][0]["island"] == "South Island"
        check(6, ["--search", "kaka"], withdrawn)
    for value in ("Test Street", "East: Example Place"):
        withdrawn = PAGE.replace(value, "<strike>" + value + "</strike>")
        data = check(page=withdrawn)
        assert data["meta"]["partial"]
        assert sum(r["addresses"] is None for r in data["results"]) == 1
    for field, other in (("Phone", "Email"), ("Email", "Phone")):
        for attr in ("hidden", 'style="text-decoration: line-through"'):
            changed = PAGE.replace(f"<li>{field}:", f"<li {attr}>{field}:", 1)
            data = check(page=changed)
            row, unaffected = data["results"]
            assert data["meta"]["partial"] and row["issues"] == [f"{field} unreadable"]
            assert row["displayed_" + field.lower()] is None and row["displayed_" + other.lower()]
            assert not unaffected["issues"]
    missing = PAGE.replace("<h4>", "<h5>", 1)
    assert check(page=missing)["meta"]["skipped_count"] == 1
    check(6, ["--search", "kaka"], missing)
    for old, new in (("tel:000", "tel:100"), ("mailto:test", "mailto:other"), ("Phone:", "Changed:")):
        data = check(page=PAGE.replace(old, new, 1))
        assert data["meta"]["partial"] and data["results"][0]["issues"] and not data["results"][1]["issues"]
    check(4, page=cli.nzfetch.Blocked("challenge"))
    limited = check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    check(5, page=cli.nzfetch.FetchError("timeout"))



from nztime import NZ
assert cli.NZ is NZ

# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import re
    entries = r"<h3>.*?(?=<h2>|<nav )"
    empty = re.sub(entries, "", PAGE, flags=re.S)
    check(6, page=empty)
    mixed = re.sub(entries, "", PAGE, count=1, flags=re.S)
    south = check(args=["--island", "south", "--search", "Wēst"], page=mixed)
    assert south["meta"]["partial"] and len(south["results"]) == 1
    assert "North Island" in south["meta"]["skipped"][0]
    assert south["results"][0] == dict(check(page=mixed)["results"][0], matched_fields=["addresses"])
    check(6, ["--island", "north"], mixed)
    check(6, final=cli.URL.rsplit("/", 1)[0])
    check(final=cli.URL + "/")
    check(6, page=PAGE.replace("h3>", "div>"))
    check(6, page=empty.replace("</h2>", "</h2>Unavailable"))

if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        tests()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
