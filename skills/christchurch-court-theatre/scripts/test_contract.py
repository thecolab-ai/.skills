#!/usr/bin/env python3
"""Test access dates against production details offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["grid"] + F["card"] + "</div>Learn More About Accessibility</html>"


def invoke(code, response, *args, detail=F["detail"]):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: ((response if url == cli.URL else detail).encode(), "text/html", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--access", "audio")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 1
    row, = data["results"]
    assert row["title"] == "The Mousetrap" and row["starts_at"] is None
    event, = invoke(0, PAGE, "--show", row["slug"])["results"]
    assert event["starts_at"] == "2027-05-15T14:00:00+12:00"
    assert event["touch_tour_at"] == "2027-05-15T12:30:00+12:00"
    assert invoke(0, PAGE, "--show", "“Thē–Mousetrap”")["results"] == [event]
    assert invoke(0, PAGE, "--show", "mouse")["results"] == [event]
    other = F["card"].replace("The Mousetrap", "Mouse’s Tale").replace("the-mousetrap", "mouses-tale")
    both = PAGE.replace(F["card"], F["card"] + other)
    assert invoke(0, both, "--show", "Mouses Tale")["results"][0]["slug"] == "mouses-tale"
    error = invoke(2, both, "--show", "mouse")["error"]
    assert "the-mousetrap" in error["message"] and "mouses-tale" in error["message"]
    invoke(2, PAGE, "--show", " ’ ")


def check_partial():
    signed = F["card"].replace("15 May", "6 May").replace("Audio Described", "NZSL")
    both = PAGE.replace(F["card"], signed + F["card"])
    good = invoke(0, both, "--show", "the-mousetrap")["results"]
    assert len(good) == 2 and good[0]["starts_at"] == "2027-05-06T18:30:00+12:00"
    varied = both.replace("The Mousetrap", "The Mousetrap (signed)", 1)
    assert invoke(0, varied, "--show", "Thē Mousetrap")["results"] == invoke(
        0, varied, "--show", "the-mousetrap")["results"]
    extra_link = both.replace("</a>", '</a><a href="https://courttheatre.org.nz/shows/other/">Other</a>', 1)
    assert invoke(0, extra_link)["meta"]["skipped_count"] == 1
    invoke(6, PAGE.replace("</html>", '<a rel = "next">More</a></html>'))
    for bad in ("unknown", "<del>2pm</del>"):
        detail = F["detail"].replace("2pm,", bad + ",")
        data = invoke(0, both, "--show", "the-mousetrap", detail=detail)
        assert data["results"] == good[:1]
        assert data["meta"]["skipped"] == ["The Mousetrap (Audio Described, 2027-05-15)"]
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--show", "the-mousetrap"]) == 0
    assert "Skipped 1 | The Mousetrap (Audio Described, 2027-05-15)" in out.getvalue()
    for old, new in (("6 May", "31 April"), ("NZSL", "Other"), ("show-accessibility", "unknown"),
                     ("6 May 2027", ""), ("The Mousetrap", "<del>The Mousetrap</del>"),
                     ("courttheatre.org.nz", "example.invalid"), ("The Mousetrap", "�")):
        page = both.replace(old, new, 1)
        data = invoke(0, page, "--show", "the-mousetrap")
        m = data["meta"]
        assert data["results"] == good[1:]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 2 and m["returned"] == 1
        assert "listing 1" in m["skipped"][0]
        if old != "The Mousetrap":
            assert "The Mousetrap" in m["skipped"][0]
        invoke(6, page, "--access", "nzsl")
    invoke(6, both, "--show", "the-mousetrap", detail="<!--" + F["detail"] + "--></html>")
    invoke(6, PAGE.replace("</html>", "<!--</html>-->"))
    invoke(6, PAGE.replace("</html>", "<p>Service unavailable</p></html>"))


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_partial()
    old = invoke(0, PAGE.replace("2027", "2001"))
    assert old["results"][0]["date"] == "2001-05-15" and "passed" in old["meta"]["warning"]
    assert cli.at("2028-01-29", "2pm").endswith("+13:00")
    invoke(2, PAGE, "--access", "nzsl")
    invoke(2, PAGE, "--access", "none")
    invoke(2, PAGE, "--show", "../terms")
    invoke(2, PAGE, "--show", "absent")
    invoke(2, PAGE, "--page", "2")
    for bad in ("", PAGE[:-8], PAGE.replace("show-item", "listing"), PAGE + '<a rel="next">',
                PAGE.replace("2027", "date"), PAGE.replace(F["card"], F["card"] * 2)):
        invoke(6, bad)
    for part in ["Accessible Performances", "Saturday", "15 May", "Audio Described"]:
        invoke(6, PAGE, "--show", "the-mousetrap", detail=F["detail"].replace(part, ""))
    withdrawn = F["detail"].replace("2pm,", "<del>2pm,</del>")
    invoke(6, PAGE, "--show", "the-mousetrap", detail=withdrawn)
    invoke(6, PAGE, "--show", "the-mousetrap", detail=F["detail"].replace("12:30pm", "3pm"))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


def check_empty():
    empty = PAGE.replace(F["card"], "")
    invoke(6, empty, "--show", "the-mousetrap")
    for bad in (empty.replace("daily-shows", "other"), empty.replace("</div>", "Unable to load</div>"),
                empty.replace("</html>", "<a rel='next'>Next</a></html>"), PAGE.replace("date-heading", "other")):
        invoke(6, bad)


def check_redirects():
    url = cli.URL
    body = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "text/html", url.removesuffix("/"))
        assert cli.read(url) == body
        fetch.return_value = (body.encode(), "text/html", url + "/maintenance")
        try:
            cli.read(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    raise SystemExit(main())
