#!/usr/bin/env python3
"""Offline tests for fleet completeness, card isolation and upstream errors."""
from contextlib import redirect_stdout
import io
import json

from smoke_test import ROOT, INDEX, PAGE, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    old = run(PAGE, index=INDEX.replace("2026", "2024"))
    assert old["results"] and "365 days" in old["meta"]["warning"]
    run(PAGE, 2, args=["unknown"])
    with redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--unknown", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2
    for bad in ("", INDEX.replace("2026", "2028"),
                INDEX.replace("+00:00", ""), INDEX.replace("lastmod", "date")):
        run(PAGE, 6, bad)
    for bad in ("", PAGE[:-10], PAGE * 2, PAGE.replace("2</span>", "3</span>"),
                PAGE.replace("/nz/en/campervans", "/au/en/campervans"), PAGE + "<a rel='next'/>",
                PAGE.replace("</html>", "<a class='next' href='/nz/en/campervans/2'>&rarr;</a></html>"),
                PAGE.replace("FilteredFleetTypeCardsBlock", "Other"), PAGE.replace("role=", "item=")):
        run(bad, 6)
    for old, new in (("Sleeps 3", "Sleeps 4"), ("Sleeps 3", ""), ("Shower", "Fridge�"),
                     ("Shower", "Shower</p><p>Shower"), ("Shower", "<del>Shower</del>"),
                     ("Shower</p>", "Shower"), ("Shower", '<span hidden>Shower</span>'),
                     ("<article>", '<article style="display:none">'), ("jucy-chaser", "jucy-condo"),
                     ("3 Berth", "4 Berth"), ("Self-contained", "")):
        doc = run(PAGE.replace(old, new, 1))
        m = doc["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"][0]["card"] == 1
        assert doc["results"][0]["sleeps_people"] == 2 and m["returned"] == 1
    duplicate = PAGE.split("</article>")[0].split("<article>")[1]
    doc = run(PAGE.replace("2<!-- -->/<!-- -->2", "3<!-- -->/<!-- -->3").replace(
        "</article>", "</article><article>" + duplicate + "</article>", 1))
    assert doc["meta"]["skipped_count"] == 2 and len(doc["results"]) == 1
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(exc, code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
