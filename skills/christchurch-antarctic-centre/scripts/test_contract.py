#!/usr/bin/env python3
"""Check malformed tickets, ambiguous prices and partial results offline."""
import json
import re

from smoke_test import ROOT, PAGES, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    run([], 2, "unknown")
    assert "over a year" in run([s.replace("2026", "2024") for s in PAGES], 0)["meta"]["warning"]
    for i, original in enumerate(PAGES):
        for bad in ("", original[:-14], original * 2, original + '<a rel="next">',
                    original + "<a class='next' href='/2/'>2</a>",
                    original.replace("2026", "2030")):
            pages = PAGES.copy()
            pages[i] = bad
            run(pages, 6)
    for i, old, new in ((0, "NZ $71", "NZ $46"),
                        (0, "except Christmas Day", ""), (0, "4.30pm", "4.65pm"),
                        (1, "$95", "$75"), (1, "not suitable", "suitable"),
                        (1, "3–4 hours", ""), (2, "paying", ""), (2, "supervised", "")):
        pages = PAGES.copy()
        assert old in pages[i]
        pages[i] = pages[i].replace(old, new)
        run(pages, 6)
    for old, new, missing in ((">Student</h3>", ">Student (ID)</h3>", "Student"),
                              ("bring ID on the day", "bring ID on the da\ufffd", "Student"),
                              ("Adult</h3>", "Amount</h3>", "Adult"),
                              ("NZ $57", "NZ $5\ufffd", "Student")):
        data = run([PAGES[0].replace(old, new), *PAGES[1:]], 0)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped"] == [missing] and meta["price_rows"] == 6
        assert missing not in data["results"][0]["general_admission"]["prices"]
    run([PAGES[0].replace("hours</p>", "hours</p>\ufffd"), *PAGES[1:]], 6)
    for field, skipped in (("$192", ["Family", "Additional Child"]), ("bring ID", ["Student"]),
                           ("Ages 5-15", ["Child"]), ("Free", ["Infant"])):
        data = run([PAGES[0].replace(field, ""), *PAGES[1:]], 0)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped"] == skipped and meta["skipped_count"] == len(skipped)
        assert not set(skipped).intersection(data["results"][0]["general_admission"]["prices"])
    for pattern in (r'<p class="h3 full-price"[^>]*>NZ \$57</p>', r'Student', r'<h3[^>]*>Student</h3>'):
        damaged = re.sub(pattern, "", PAGES[0], count=1)
        data = run([damaged, *PAGES[1:]], 0)
        meta = data["meta"]
        assert meta["skipped"] == ["Student"] and meta["partial"] and meta["price_rows"] == 6
        assert data["results"][0]["general_admission"]["prices"]["Family"]["price_nzd"] == "NZ $192"
    data = run([PAGES[0].replace(">Family</h3>", "></h3>"), *PAGES[1:]], 0)
    assert data["meta"]["skipped"] == ["Family", "Additional Child"]
    run([PAGES[0].replace("price-item", "removed", 1), *PAGES[1:]], 6)
    run([PAGES[0].replace(">Student</h3>", ">Family</h3>"), *PAGES[1:]], 6)
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = run([PAGES[0], exc], code)
        assert data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
