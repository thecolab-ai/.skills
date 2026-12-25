#!/usr/bin/env python3
"""Offline sitemap and service kit guard checks."""
import json
import sys

import cli
from smoke_test import ROOT, LINKS, KIT, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    for arg in ("", "0", "66", "../kit", "--page"):
        invoke(arg, expected=2)
    for page in ("", LINKS[:-14], LINKS.replace("service-kit", "garden-kit")):
        invoke(pages=[page], expected=6)
    assert invoke(pages=[LINKS.replace("2026-", "2099-")])["results"][0]["sitemap_modified"] is None
    first = LINKS.splitlines()[1]
    for broken in (LINKS.replace(first, first * 2), LINKS.replace("kit-7", "kit-x"),
                   LINKS.replace(cli.ROOT, "https://invalid.example", 1)):
        meta = invoke("37", pages=[broken, KIT])["meta"]
        assert meta["partial"] and meta["verified_links"] == 1
        invoke("7", pages=[broken], expected=6)
    for before, after in (("AUD", "USD"), ("35.20", "25.20"), ("42410074101", "42410074100"),
                          ("290871694", "999999999"), ("</html>", ""), ("10% GST", "ex GST"),
                          ("$35.20", "<del>$35.20</del>"), ("Service Kit 37", "Service Kit 38")):
        altered = KIT.replace(before, after, 1)
        assert altered != KIT
        invoke("37", pages=[LINKS, altered], expected=6)
    for phrase in ("for", "includes"):
        for symbol in ("&gt;", "<"):
            changed = KIT.replace("37 for BG", f"37 {phrase} BG").replace("&gt; 290", symbol + " 290")
            if symbol == "<":
                changed = changed.replace("&gt; 291", "> 291")
            note, = invoke("37", pages=[LINKS, changed])["results"][0]["machine_number_notes"]
            sign = "<" if symbol == "<" else ">"
            assert f"{phrase} BG 86 (machine number {sign} 290871694) and SH 86 (machine number > 291051831)" in note, note
    invoke(pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke("37", pages=[LINKS, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="30")], expected=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
