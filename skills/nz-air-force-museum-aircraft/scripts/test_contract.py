#!/usr/bin/env python3
"""Check aircraft cards and unaltered specification labels."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX, PAGE = [(ROOT / f"tests/fixtures/{key}.html").read_text(encoding="utf-8") for key in ("index", "profile")]
SHOW = ["show", "sample-h-220"]


def offline(args, page=INDEX, final=None):
    url = cli.SOURCE_URL + (args[1] + "/" if args[0] == "show" else "")
    reply = (page.encode(), "text/html", final or url)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
        return cli.lookup([*args, "--json"])


def fixtures():
    data = offline(["search", "H220"])
    assert data["meta"]["total"] == data["meta"]["returned"] == 2 and not data["meta"]["partial"]
    assert data["results"][1]["title"] == "Sample H-220 ‘Test 2’"
    assert offline(["search", "test2"])["results"] == data["results"][1:]
    found = offline(SHOW, PAGE)
    row, = found["results"]
    assert row["slug"] == data["results"][0]["slug"] and row["url"] == data["results"][0]["url"]
    assert row["specification_lines"] == ["Replica", "Display identity: T001", "On display in the Example Room"]
    assert found["meta"]["latest_data"] == "2025-01-01T22:42:41+00:00"
    removed = PAGE.replace('<p>On display in the <a href="/example/">Example Room</a></p>', "")
    assert offline(SHOW, removed)["results"][0]["specification_lines"] == row["specification_lines"][:2]


def card_search():
    page = INDEX.replace("</a>", '<p class="3">Replica NZ1707. A Cessna O-2A and Test 2.</p></a>', 1)
    for query in ("NZ 1707", "“Céssna O–2A”", "replica"):
        data = offline(["search", query], page)
        row, = data["results"]
        assert row["slug"] == "sample-h-220" and row["matched_in"] == "card description"
        assert data["meta"]["total"] == 2 and "mentions only" in data["meta"]["note"]
    assert offline(["search", "Test 2"], page)["results"] == offline(["search", "Test 2"])["results"]
    assert offline(["search", "NZ"], page)["error"]["code"] == 2
    # A missing character must not turn a damaged serial into another one.
    for broken in (page.replace("NZ1707", "NZ17�07"), page.replace("</p>", "")):
        uncertain = offline(["search", "NZ1707"], broken)
        assert not uncertain["results"] and uncertain["error"]["code"] == 6
        assert uncertain["meta"]["skipped"] == ["card 1"]
        assert offline(["search", "H220"], broken)["results"] == offline(["search"])["results"]
    broken = INDEX.replace('href="https://airforcemuseum.co.nz/aircraft/sample-h-220/" ', "")
    data = offline(["search"], broken)
    assert data["meta"]["skipped"] == ["card 1"] and data["meta"]["returned"] == 1
    reordered = INDEX.replace('<a href=', '<a class="hp-card" href=').replace('/" class="hp-card">', '/">')
    assert offline(["search"], reordered)["results"] == offline(["search"])["results"]


def profile_identity():
    url = cli.SOURCE_URL + SHOW[1] + "/"
    other = cli.SOURCE_URL + "different/"
    og = PAGE.replace('<link rel="canonical" href=', '<meta property="og:url" content=')
    assert offline(SHOW, og)["results"] == offline(SHOW, PAGE)["results"]
    for bad in (og.replace(url, other), og.replace("og:url", "og:image"),
                og + og.splitlines()[0], og.replace(url, other).splitlines()[0] + PAGE,
                PAGE.replace(url, other).splitlines()[0] + og):
        assert offline(SHOW, bad)["error"]["code"] == 6
    assert offline(SHOW, og, other)["error"]["code"] == 6
    missing = "https://airforcemuseum.co.nz/404-page/"
    assert offline(SHOW, "", missing)["error"]["code"] == 2
    assert offline(["search"], "", missing)["error"]["code"] == 6


def hostile():
    for args in [["search", "  "], ["search", "\u0304"], ["search", "missing"], ["search", "--page", "2"],
                 ["show", "../test"], ["show", "https://example.org"]]:
        assert offline(args)["error"]["code"] == 2
    for bad in (INDEX.replace("<main", "<link rel=next href='/more/'><main"),
                INDEX[:-10], INDEX.replace("2023-", "2099-"), INDEX.replace("Aircraft", "A\ufffdcraft"),
                INDEX.replace("hp-card", "other"),
                INDEX.replace("</main>", '<a rel="next">Next</a></main>'), "", PAGE):
        assert offline(["search"], bad)["error"]["code"] == 6
    for bad in (INDEX.replace("Sample H-220", "\ufffdample H-220", 1),
                INDEX.replace("Sample H-220", "&#xfffd;ample H-220", 1),
                INDEX.replace("Sample H-220", "", 1), INDEX.replace("/sample-h-220/", "/../", 1)):
        meta = offline(["search"], bad)["meta"]
        assert meta["partial"] and meta["skipped"] == ["card 1"] and meta["returned"] == 1
        assert offline(["search", "nope"], bad)["meta"]["skipped_count"] == 1
    for bad in (PAGE.replace("Replica", "Repl\ufffdca"), PAGE.replace("Specifications", "Related"), PAGE.replace("sample-h", "other-h"),
                PAGE.replace("Replica", "<del>Replica</del>"), PAGE.replace("</p>", "", 1)):
        assert offline(SHOW, bad)["error"]["code"] == 6
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (missing, 2)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.lookup(SHOW)
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


def check_incomplete_search():
    import io
    from contextlib import redirect_stdout

    from contextlib import redirect_stderr

    damaged = INDEX.replace("Sample H-220", "", 1)
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(out), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged.encode(), "text/html", cli.SOURCE_URL)):
            assert cli.main(["search", "nope"] + flags) == 6, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["partial"] and payload["error"]["code"] == 6
        assert "Partial list" in out.getvalue()


def check_empty():
    empty = INDEX.split("</h1>")[0] + "</h1></main></html>"
    assert offline(["search"], empty)["error"]["code"] == 6
    for bad in (empty.replace("</main>", "Unable to load</main>"), empty.replace("</html>", "<a rel='next'></a></html>")):
        assert offline(["search"], bad)["error"]["code"] == 6

if __name__ == "__main__":
    card_search()
    check_empty()
    check_incomplete_search()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    from contract_test import audit_skill

    report = audit_skill(ROOT)
    fixtures()
    profile_identity()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
