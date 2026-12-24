#!/usr/bin/env python3
"""Test lookup scope and fail closed on mismatched or incomplete pages."""
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import DOC, EVENT, INDEX, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, doc=DOC, index=INDEX, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=failure or [index, doc]):
        result = cli.lookup(list(args))
    assert result.get("error", {}).get("code", 0) == expected, result
    assert bool(result["results"]) == (expected == 0)
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    return result


def title_urls():
    args = ["--event", "wishful-thinking"]
    title_url = cli.SITE + "/Wishful%20Thinking"
    route = json.dumps({"props": {"pageProps": {"globalUrls": {"currentUrl": EVENT["url"]}}}})
    doc = DOC.replace(EVENT["url"], title_url).replace(
        "</html>", f'<script id="__NEXT_DATA__" type="application/json">{route}</script></html>')
    result = invoke(*args, doc=doc)
    assert result["results"][0]["url"] == EVENT["url"]
    escaped = doc.replace("Wishful%20Thinking", "Wishful's%20Thinking").replace("Wishful Thinking", "Wishful's Thinking")
    invoke(*args, doc=escaped.replace("Wishful's", "Wishful&#x27;s", 2))
    for bad in (doc.replace(cli.SITE + "/Wishful", cli.SITE + ".invalid/Wishful"),
                doc.replace(EVENT["url"], cli.PREFIX + "rohtko"),
                doc.replace("Wishful%20Thinking", "Other", 1),
                doc.replace("<h1>Wishful", "<h1>Other"), doc.replace("Tickets", "Offers")):
        invoke(*args, expected=6, doc=bad)


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    title_urls()
    args = ["--event", "wishful-thinking"]
    assert invoke("--search", "*")["meta"]["returned"] == 2
    row, = invoke("--search", "THINK wish")["results"]
    assert row["slug"] == args[1]
    badge = '<div class="event-status black "><i></i>Stand By</div>'
    out = invoke(*args, "--json", doc=DOC.replace("</html>", badge + "</html>"))
    assert out["results"][0]["page_labels"] == ["Stand By"]
    for bad in (["--search", " "], ["--search", "unknown"], ["--event", "../x"], ["--event", "unknown"]):
        invoke(*bad, expected=2)
    for old, new in (("EventScheduled", "EventCancelled"), ("2026-12-27", "2026-12-19"),
                     ("+08:00", "+11:00"), ("</html>", ""), ("Tickets", "Offers"), ("aria-label", "title"),
                     ("wishful-thinking", "other"), ("<h1>Wishful", "<h1>Changed")):
        invoke(*args, expected=6, doc=DOC.replace(old, new, 1))
    for bad in (INDEX[:-6], INDEX.replace("2026", "2099"), INDEX.replace("rohtko", "wishful-thinking")):
        invoke(*args, expected=6, index=bad)
    invoke(*args, expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(*args, expected=5, failure=[INDEX, cli.nzfetch.FetchError("unavailable")])
    rate = invoke(*args, expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
