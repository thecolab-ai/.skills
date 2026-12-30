#!/usr/bin/env python3
"""Check identity, pickup restrictions and failure paths offline."""
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGES, XML, cli, fixture, run
from contract_test import audit_skill


def check_branch_names_and_source():
    for name, slug in (("“Āuckland – Airport”", "auckland-airport"), ("Auckland City", "auckland-city"),
                       ("Wellington Airport", "wellington"), ("Invercargill", "invercargill-airport"),
                       ("Waiheke Island", "waiheke"), ("Greymouth Railway Station", "greymouth"),
                       ("Greymouth Train Station", "greymouth")):
        result = run(name, [XML, PAGES[slug]])
        assert result["meta"]["source_url"] == cli.BASE + slug + "/"
    for name in ("Nelson", "Christchurch", "Dunedin", "Queenstown"):
        assert cli.branch_slug(name + " Airport") == name.lower()
    run("Greymouth Airport", [], 2)
    url = cli.BASE + "wellington/"
    phone = '<dl><dt>Branch landline</dt><dd><a href="tel:+6495550100">+64 9 555 0100</a></dd></dl>'
    page = PAGES["wellington"].replace("<article>", "<article>" + phone)
    run("wellington", [XML, page.replace("555 0100", "555 0200")], 6)
    run("wellington", [XML, page.replace("5550100", "").replace("555 0100", "")], 6)
    unresolved = PAGES["wellington"].replace("Contact branch", "Call the above number")
    run("wellington", [XML, unresolved], 6)
    key = "invercargill-airport"
    run(key, [XML, PAGES[key].replace("6:15pm", "19:15pm")], 6)
    for index, final in ((cli.INDEX, url), (cli.BASE, url), (cli.INDEX, url + "?other")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (XML.encode(), "application/xml", index), (page.encode(), "text/html", final)]):
            result = cli.lookup(["wellington"])
        if index == cli.INDEX and final == url:
            assert result["results"][0]["branch_landline"] == "+64 9 555 0100"
        else:
            assert result["error"]["code"] == 6 and not result["results"]


if __name__ == "__main__":
    check_branch_names_and_source()
    report = audit_skill(ROOT)
    fixture()
    for name in ("auckland", "unknown", "--page", "../greymouth"):
        run(name, [], 2)
    key = "auckland-airport"
    auck = PAGES[key]
    for page in ("", auck[:-10], auck * 2, auck + "<link rel='next'>", PAGES["auckland-city"],
                 auck.replace("07:15", "24:75"), auck.replace("01:30", "<del>01:30</del>"),
                 auck.replace("07:15", "<span hidden>07:15</span>"), auck.replace("Office open", "Shuttle operating")):
        run(key, [XML, page], 6)
    for branch, token in (
            (key, "Shuttle operating"), (key, "mandatory"), (key, "24 hrs"), (key, "pick-up,"),
            ("wellington", "key drop box"), ("auckland-city", "don’t offer"), ("waiheke", "check in online"),
            ("greymouth", "arrangement"), ("invercargill-airport", "18 hours"),
            ("invercargill-airport", "6:15pm"), ("invercargill-airport", "Pre-arranged")):
        assert token in PAGES[branch]
        run(branch, [XML, PAGES[branch].replace(token, "", 1)], 6)
    for xml in ("", XML.replace("2026", "2030"), XML.replace("lastmod", "date")):
        run(key, [xml], 6)
    assert "stale" in run(key, [XML.replace("2026", "2024"), auck])["meta"]["warning"]
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = run(key, [XML, exc], code)
        assert data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
