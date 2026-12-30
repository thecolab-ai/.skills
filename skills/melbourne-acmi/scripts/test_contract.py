#!/usr/bin/env python3
"""Offline ACMI programme and malformed page checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 23, tzinfo=cli.timezone.utc)
        return run(args, expected, feed, failure)


def run(args, expected, feed, failure):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(feed.encode(), "text/html", cli.URL),
                      side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    assert invoke("--free", "--kind", "film")["results"][0]["title"] == "Neuromancer"
    assert invoke("--title", "LIFE")["meta"]["returned"] == 1
    invoke("--title", "unknown", expected=2)
    invoke("--title", " ", expected=2)
    invoke("--kind", "unknown", expected=2)
    invoke("--title", "life", "--free", expected=2)
    action = '<a><span class="button__label group"><span>Register Interest</span></span></a>'
    feed = SAMPLE.replace("</article></html>", action + "</article></html>")
    film, = invoke("--free", feed=feed)["results"]
    assert film["action_labels"] == ["Register Interest"]
    inline = feed.replace(action, action + '<script type="application/json">{"text":"metadata"}</script>')
    assert invoke("--free", feed=inline)["results"] == [film]
    assert invoke(feed=feed)["results"][0]["action_labels"] == []
    for bad in ("", "Register �", "Register &#xfffd;"):
        broken = feed.replace("Register Interest", bad)
        assert invoke(feed=broken)["meta"]["skipped_count"] == 1
        invoke("--free", feed=broken, expected=6)
    for old, new, skipped in [("event-card__label", "changed", "Lifelike"), ("7pm", "", "Neuromancer"),
                              ("7pm", "�", "Neuromancer"), ("</a>", "", "Lifelike"),
                              ("lifelike/", "other/", "Lifelike"), ("lifelike/", "lifelike/?x", "Lifelike"),
                              ('"@type": "ScreeningEvent"', 'invalid', "Neuromancer")]:
        broken = SAMPLE.replace(old, new, 1)
        doc = invoke(feed=broken)
        assert doc["meta"]["listed"] == 2 and doc["meta"]["skipped_count"] == 1
        assert skipped in doc["meta"]["skipped"][0]
        assert [x["title"] for x in doc["results"]] == [x for x in ("Lifelike", "Neuromancer") if x != skipped]
        assert invoke("--title", skipped, feed=broken, expected=6)["meta"]["skipped_count"] == 1
    invoke(feed=SAMPLE.replace("<article ", "<!--<article ", 1).replace("</article>", "</article>-->", 1), expected=6)
    dup = invoke(feed=SAMPLE.replace("lifelike/", "neuromancer/"), expected=6)
    assert dup["meta"]["skipped_count"] == 2
    broken_dup = SAMPLE.replace("lifelike/", "neuromancer/").replace("7pm", "")
    assert invoke(feed=broken_dup, expected=6)["meta"]["skipped_count"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(feed.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--free"]) == 0
    assert "Register Interest" in out.getvalue()
    for old, new in [("</html>", ""),
                     ("</html>", '<a rel="next"></a></html>')]:
        invoke(feed=SAMPLE.replace(old, new, 1), expected=6)
    invoke(expected=6, feed=SAMPLE.replace("</html>", "<link REL = 'alternate NeXt'></html>"))
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


def check_empty():
    import re
    empty = re.sub(r'<article.*?</article>|<script type="application/ld\+json">\{"url".*?</script>', "", SAMPLE, flags=re.S)
    invoke(expected=6, feed=empty)
    invoke(expected=6, feed=re.sub(r'"dateModified": "[^"]+"', '"dateModified": null', empty))
    invoke(expected=6, feed="Maintenance")
    for path, code in ((cli.URL.rstrip("/"), 0), (cli.URL + "archive/", 6)):
        invoke(expected=code, failure=[(SAMPLE.encode(), "text/html", path)])
    invoke(expected=6, feed=SAMPLE.replace("article", "aside"))


if __name__ == "__main__":
    check_empty()
    assert "Stale" in invoke(feed=SAMPLE.replace("2026-12-21", "2024-01-01", 1))["meta"]["notice"]
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    main()
