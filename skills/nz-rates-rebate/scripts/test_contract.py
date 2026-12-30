#!/usr/bin/env python3
"""Verify rating year, figures, conditions and document links."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
NOW = cli.datetime(2026, 12, 1, tzinfo=cli.nztime.NZ)


def check(pages, code=0, now=NOW, args=(), redirect=None):
    replies = iter(pages)

    def reply(url, **kwargs):
        page = next(replies)
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", redirect or url.removesuffix("/")

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=now):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] == 1
    return data


def check_fixtures():
    check([*PAGES[:2], PAGES[2] + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>'], 6)
    check([*PAGES[:2], PAGES[2] + '<a data-rel="next" rel="next-week">Calendar</a>'], 0)
    check(PAGES, 6, redirect=cli.BASE)
    data = check(PAGES)
    meta = data["meta"]
    assert meta["latest_data"] == "2026-08-14" and len(meta["sources"]) == 3
    row, = data["results"]
    assert row["maximum_rebate_nzd"] == 830 and row["income_from"] == "2025-04-01"
    assert row["due_to_council"] == "2027-06-30" and row["income_to"] == "2026-03-31"
    assert row["household_income_for_maximum_nzd"] == 33210
    assert row["supergold_household_income_for_maximum_nzd"] == 46400
    assert len(row["application_documents"]) == 4 and len(row["form_links"]) == 3
    notes = row["application_notes"]
    assert not meta["partial"] and meta["skipped_count"] == 0
    assert "village manager" in notes["retirement-village"]
    assert "whole property" in notes["company-share-apartment"]
    assert "apply every year" in notes["annual_application"] and "drop off" in notes["delivery"]
    assert "dependants’ income" in notes["household_income"]
    delivery = "<p>Post or drop off your application to the council.</p>"
    section = "<h2>Give your application to the council</h2>\n" + delivery
    for application in (PAGES[0].replace(section, "<!--" + section + "-->"),
                        PAGES[0].replace(delivery, "<p>&nbsp;</p>")):
        partial = check([application, *PAGES[1:]])
        assert partial["meta"]["skipped"] == ["application: delivery"]
        assert "delivery" not in partial["results"][0]["application_notes"]
        assert partial["results"][0]["maximum_rebate_nzd"] == 830
    changed = check([PAGES[0].replace("your village manager", "the manager"), *PAGES[1:]])
    assert "the manager" in changed["results"][0]["application_notes"]["retirement-village"]
    missing = check([PAGES[0].replace("a retirement village</h3>", "a village</h3>"), *PAGES[1:]])
    assert missing["meta"]["partial"] and missing["meta"]["skipped_count"] == 1
    assert missing["meta"]["skipped"] == ["application: retirement-village"]
    assert len(missing["results"][0]["application_notes"]) == 4
    pages = iter([PAGES[0], PAGES[1], PAGES[2].replace("How to get the rebate every year", "Changed")])
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (next(pages).encode(), "", url)), \
            patch.object(cli.nztime, "now", return_value=NOW), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main([]) == 0
    assert "Unverified notes 1 maximum: annual_application" in err.getvalue()
    assert "village manager" in out.getvalue()
    assert "2026-2027" in row["form_links"]["application"]
    check(PAGES, now=cli.datetime(2027, 6, 30, 23, tzinfo=cli.nztime.NZ))
    check(PAGES, 6, now=cli.datetime(2027, 7, 1, tzinfo=cli.nztime.NZ))
    for index, a, b in ((2, "$830.", "$830.50."), (1, "$33,210", "$33,210.25"),
                        (0, "2026-2027", "2025-2026"), (0, "30 June 2027", "1 June 2027"),
                        (0, "Your application must include", "Other"), (1, "$46,400", "$46,500"),
                        (0, "proof of your total household income before tax", "&nbsp;"),
                        (1, "may still get a rebate", "missing"), (1, "31 March 2026", "31 March 2025"),
                        (2, "$830", "unknown"), (2, "</html>", "")):
        pages = PAGES.copy()
        pages[index] = pages[index].replace(a, b, 1)
        check(pages, 6)
    check([""], 6)
    check([], 2, args=["--page", "2"])
    check([], 2, args=["unknown"])
    check([cli.nzfetch.Blocked("blocked")], 4)
    check([PAGES[0], cli.nzfetch.FetchError("unavailable")], 5)
    assert check([cli.nzfetch.RateLimited("429", retry_after="45")], 4)["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("rates, thresholds, rollover, dates, forms and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
