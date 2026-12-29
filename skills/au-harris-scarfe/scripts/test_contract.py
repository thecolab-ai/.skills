#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, SAMPLE

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.ROOT)
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["socks"]
    result = run(search, [SAMPLE], 0)
    for css, price in (
        ("", '<span style="text-decoration: line-through">$7-$9.99</span>'),
        ("<style>p.price-now{ text-decoration-line: line-through !important }</style>", "$7-$9.99"),
    ):
        partial = run(search, [css + SAMPLE.replace("$7-$9.99", price)], 0)
        assert partial["results"] == result["results"][1:] and partial["meta"]["skipped_count"] == 1
    assert not result["meta"]["paging_complete"]
    assert result["results"][0]["full_aud"] == "$15"
    assert not result["results"][0]["online_only_label"]
    badge = '<span class="overlay-text"> ONLINE ONLY</span>'
    labelled = SAMPLE.replace('<div itemprop="name"', badge + '<div itemprop="name"', 1)
    assert [r["online_only_label"] for r in run(search, [labelled], 0)["results"]] == [True, False]
    with patch.object(cli, "fetch", return_value=labelled), redirect_stdout(StringIO()) as out:
        assert cli.main(search) == 0
    assert out.getvalue().count("ONLINE ONLY") == 1
    withdrawn = SAMPLE.replace("$7-$9.99", "<del>$7-$9.99</del>")
    partial = run(search, [withdrawn], 0)
    assert partial["results"] == result["results"][1:] and partial["meta"]["skipped_count"] == 1
    broken = run(search, [SAMPLE.replace("price-was", "unknown")], 0)
    assert "Example Pack BP123" in broken["meta"]["skipped"][0]
    normalised = run(["“men’s–sōcks”"], [SAMPLE.replace("socks", "mens socks")], 0)
    assert normalised["meta"]["source_url"].endswith("?text=mens+socks")
    assert "mens socks" in normalised["meta"]["scope"]
    literal = run(["men's socks", "--literal"], [SAMPLE.replace("socks", "men&#39;s socks")], 0)
    assert literal["meta"]["source_url"].endswith("?text=men%27s+socks")
    assert literal["results"] == result["results"]
    run(["’"], [], 2)
    single = SAMPLE.replace("': 5", "': 2").replace("(5)", "(2)").replace('count="3"', 'count="1"')
    assert run(search, [single], 0)["meta"]["paging_complete"]
    run([" "], [], 2)
    run(search + ["--page", "2"], [], 2)
    run(search, ["'search-results': 0 We were unable to find any results for your search.</html>"], 6)
    for old, new in (("price-was", "unknown"), ("$7-", "$17-"), ("FRIENDS", "SAVE"),
                     ("AUD", "NZD"), ("socks", "shoes"), ('page="0"', 'page="1"'),
                     ("</html>", ""), ("BP124", "BP123"), ("(5)", "(4)"), (cli.CARD, "")):
        if old in ("price-was", "$7-", "FRIENDS", "BP124"):
            partial = run(search, [SAMPLE.replace(old, new)], 0)
            assert partial["meta"]["skipped_count"] == 1 and len(partial["results"]) == 1
        else:
            run(search, [SAMPLE.replace(old, new)], 6)
    run(search, [cli.nzfetch.FetchError("timeout")], 5)
    run(search, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(search, [limited], 4)["error"]["retry_after"] == "20"
    moved = (b"", "text/html", cli.ROOT + "b/BRAND")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=moved):
        assert cli.lookup(search)["error"]["code"] == 2


def check_empty_listing():
    import io
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    query = "zzqxv9002 odd"

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch", return_value=source), redirect_stdout(output):
            code = cli.main([query] + options)
        return code, output.getvalue()

    previous = (SAMPLE.split("PRODUCTS")[0].replace("': 5", "': 0")
                + '<meta name="keywords" content="socks" />'
                + '<div class="search-term">We were unable to find any results for your search.</div></html>')
    assert run(["socks"], [previous], 0)["meta"]["total"] == 0
    run(["shoes"], [previous], 6)
    run(["socks"], [previous + "Under maintenance"], 6)
    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No products listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No products listed" in text
    for value in ("", "shoes"):
        conflict = f'<input id="searchQuery" name="text" value="{value}"/>'
        assert invoke(empty.replace("</html>", conflict + "</html>"), ["--json"])[0] == 6
        reordered = f"<input name='text' value='{value}' id='searchQuery'/>"
        assert invoke(empty.replace("</html>", reordered + "</html>"), ["--json"])[0] == 6
    assert invoke(empty.replace(query, "shoes"), ["--json"])[0] == 6
    assert invoke(empty.replace("</html>", SAMPLE.split("PRODUCTS")[1]), ["--json"])[0] == 6
    assert invoke(empty.replace("'search-results' : 0", "'search-results' : 0.1"), ["--json"])[0] == 6
    assert invoke(empty.replace("search-empty", "other"), ["--json"])[0] == 6
    assert invoke(empty.replace("search-term", "unavailable"), ["--json"])[0] == 6
    assert invoke(empty.replace("</html>", "<p>Scheduled maintenance</p></html>"), ["--json"])[0] == 6
    assert invoke(empty.replace('class="search-returned"', 'class="search-returned" hidden'), ["--json"])[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for target, code in (("search?text=zzqxv9002%20odd", 0), ("search/", 2),
                             ("search/?text=shoes", 2), ("other?text=zzqxv9002+odd", 2)):
            root = cli.ROOT.replace(cli.HOST, cli.HOST + ":443")
            fetch.return_value = (empty.encode(), "text/html", root + target)
            assert cli.lookup([query]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_empty_listing()
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["price labels", "paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
