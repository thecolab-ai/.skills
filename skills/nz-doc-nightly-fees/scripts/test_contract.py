#!/usr/bin/env python3
"""Check partial results, no cross-category borrowing and closed failures."""
import json

from smoke_test import ROOT, PAGES, XML, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    run("alpine", [], 2)
    run("--page", [], 2)
    hut, camp = PAGES["hut"], PAGES["campsite"]
    for page in ("", hut[:-10], hut * 2, hut + "<link rel='next'>", camp,
                 hut.replace("Age ranges", "Age"), hut.replace("18+", ""), hut.replace("prices might vary", "")):
        run("hut", [XML, page], 6)
    run("campsite", [XML, camp.replace("fee of", "")], 6)
    for key, token, missing in (
            ("hut", "$6.25", "Serviced huts"), ("hut", "weekend or seasonal", "Serviced huts"),
            ("hut", "Fees to camp at the huts:", "Standard huts"),
            ("hut", "Youth/Child", "Standard huts"), ("hut", "Serviced alpine huts", "Individually priced huts"),
            ("campsite", "Powered sites where available", "Standard campsites"),
            ("campsite", "$20-28", "Serviced campsites"), ("campsite", "Infant", "Serviced campsites"),
            ("campsite", "<p>Free</p>", "Basic campsites")):
        data = run(key, [XML, PAGES[key].replace(token, "", 1)])
        meta = data["meta"]
        assert meta["partial"] and meta["skipped"] == [missing], (token, meta)
        assert meta["returned"] == meta["total"] - 1
        assert missing not in {r["category"] for r in data["results"]}
    for kind, fee, markup in (
            ("hut", "$6.25", "<del>$6.25</del>"), ("hut", "$25", "<s>$25</s>"),
            ("campsite", "$20-28", "<strike>$20-28</strike>"),
            ("campsite", "$25", '<span style="text-decoration:line-through">$25</span>')):
        data = run(kind, [XML, PAGES[kind].replace(fee, markup, 1)])
        meta = data["meta"]
        assert meta["partial"] and meta["skipped"] == [f"Serviced {kind}s"], markup
        assert meta["returned"] == meta["total"] - 1
        assert f"Serviced {kind}s" not in {r["category"] for r in data["results"]}
    run("hut", [XML, hut.replace("18+", "<s>18+</s>")], 6)
    run("campsite", [XML, camp.replace("two adults", "<del>two adults</del>")], 6)
    for kind, page in PAGES.items():
        for name in cli.GROUPS[kind]:
            data = run(kind, [XML, page.replace(name + "</h2>", "</h2>")])
            assert data["meta"]["missing"] == [name] and data["meta"]["partial"]
            assert data["meta"]["total"] == len(cli.GROUPS[kind])
    for xml in ("", XML.replace("2026", "2030"), XML.replace("lastmod", "date")):
        run("hut", [xml], 6)
    assert "stale" in run("hut", [XML.replace("2026", "2024"), hut])["meta"]["warning"]
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = run("hut", [XML, exc], code)
        assert data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
