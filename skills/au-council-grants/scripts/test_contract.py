#!/usr/bin/env python3
"""Exercise the CLI against recorded markup without network access."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def invoke(city, expected, page="", error=None, args=(), calls=None):
    output = io.StringIO()
    with patch.object(cli, "read_text", return_value=page, side_effect=error) as fetch:
        with contextlib.redirect_stdout(output):
            code = cli.main([city, *args, "--json"], now=smoke_test.NOW)
    assert fetch.call_count == (calls if calls is not None else (0 if expected == 2 else 1))
    payload = json.loads(output.getvalue())
    assert code == expected, payload
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    assert payload["meta"]["retrieved_at"].endswith("Z")
    return payload


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    smoke_test.fixtures()
    page = smoke_test.SAMPLE.read_text(encoding="utf-8")
    empty = page.split(cli.CURRENT)[0] + cli.CURRENT + "<script" + page.split("<script", 1)[1]
    invoke("melbourne", 6, empty)
    # Same SmartyGrants template, recorded when this council had no rounds.
    notice = smoke_test.SAMPLE.with_name("empty.html").read_text()
    invoke("melbourne", 6, notice)
    with patch.dict(cli.PORTALS, melbourne=("Wollongong City Council", cli.PORTALS["melbourne"][1])):
        data = invoke("melbourne", 0, notice)
        assert data["results"] == [] and "No rounds listed" in data["meta"]["notice"]
        for conflict in ("<p>Unable to load rounds</p>", '<a rel = "next" href="/more">More</a>',
                         "<h1>Another Council</h1>"):
            invoke("melbourne", 6, notice.replace("<h2>", conflict + "<h2>"))
        invoke("melbourne", 6, notice.replace("There are no rounds", "Unavailable"))
        invoke("melbourne", 6, notice.replace("</main>", "Maintenance</main>"))
        with patch.object(cli, "read_text", return_value=notice), contextlib.redirect_stdout(io.StringIO()) as out:
            assert cli.main(["melbourne"]) == 0 and "No rounds listed" in out.getvalue()
    data = invoke("melbourne", 0, page)
    assert data["meta"]["source_url"] == cli.PORTALS["melbourne"][1]
    assert data["meta"]["total"] == len(data["results"]) == 3
    assert data["meta"]["paging_complete"]
    partial = invoke("melbourne", 0, page.replace("2026", "2024"))
    assert partial["meta"]["skipped"] == [data["results"][0]["title"]]
    assert partial["results"] == data["results"][1:]
    invoke("unknown", 2)
    invoke("brisbane", 6, page)
    for broken in ("", page[:-12], page.replace("sg-indent", "changed"),
                   page.replace("Submissions", "Unknown"), page.replace("<script>", '<a href="?page=2">Next</a><script>')):
        invoke("melbourne", 6, broken)
    for old, new in (("sg-indent", "changed"), ("close ", "until "), ("AEDT", "X"),
                     ("December", "February"), ("now open", "delayed"), ("round80", "wrong")):
        partial = invoke("melbourne", 0, page.replace(old, new, 1))
        assert partial["meta"]["skipped"] == ["Office grant"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == data["results"][1:]
    with patch.object(cli, "read_text", return_value=page.replace("AEDT", "X", 1)), \
            contextlib.redirect_stdout(io.StringIO()) as out:
        assert cli.main(["City of Melbourne", "--find", "local"], now=smoke_test.NOW) == 0
        assert "Skipped 1" in out.getvalue() and "Office grant" in out.getvalue()
        assert "Local grant" in out.getvalue() and "Arts & culture" not in out.getvalue()
    duplicate = page.replace("round457", "round80")
    # The same public link cannot verify two different rounds.
    ambiguous = invoke("melbourne", 0, duplicate)
    assert ambiguous["meta"]["skipped"] == ["Office grant", "Local grant"]
    assert ambiguous["results"] == data["results"][2:]
    invoke("melbourne", 6, duplicate, args=("--find", "Office"))
    same_path = duplicate.replace("December", "February")
    assert invoke("melbourne", 0, same_path)["results"][0]["title"] == "Local grant"
    invoke("melbourne", 6, page.replace("</main>", '<div class="sg-indent">Other</div></main>'))
    search = page.replace("Local grant", "Māyor’s grant – North")
    found = invoke("City of Melbourne", 0, search, args=("--find", "North-Mayors"))
    assert found["meta"]["total"] == 3 and found["meta"]["returned"] == 1
    assert found["results"][0]["title"] == "Māyor’s grant – North"
    invoke("melbourne", 2, page, args=("--find", "nothing"), calls=1)
    invoke("melbourne", 2, page, args=("--find", " ’ "))
    invoke("melbourne", 6, page.replace("AEDT", "X", 1), args=("--find", "Office"))
    assert cli.instant("midnight (end of day) 31 March 2027 (ACDT).").isoformat() == "2027-04-01T00:00:00+10:30"
    invoke("perth", 4, error=cli.nzfetch.Blocked("403 blocked"))
    invoke("perth", 5, error=cli.nzfetch.FetchError("timeout"))
    limited = invoke("perth", 4, error=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(report))


def check_empty():
    from contextlib import redirect_stdout

    page = smoke_test.SAMPLE.read_text(encoding="utf-8")
    heading = cli.UPCOMING.search(page)
    mixed = page[:page.index(cli.CURRENT) + len(cli.CURRENT)] + page[heading.start():]
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "read_text", return_value=mixed):
            assert cli.main(["melbourne"] + flags, now=smoke_test.NOW) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert len(payload["results"]) == 1 and payload["results"][0]["section"] == "upcoming"
        assert "No current rounds listed" in out.getvalue()
    empty = mixed[:mixed.index(cli.CURRENT) + len(cli.CURRENT)] + mixed[mixed.index("<script"):]
    invoke("melbourne", 6, empty.replace("</main>", "Unable to load</main>"))


def check_redirects():
    url = cli.PORTALS["melbourne"][1]
    body = smoke_test.SAMPLE.read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "text/html", url.removesuffix("/"))
        assert cli.read_text(url) == body
        fetch.return_value = (body.encode(), "text/html", url + "/maintenance")
        try:
            cli.read_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    main()
