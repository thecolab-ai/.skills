#!/usr/bin/env python3
"""Verify product copies, conditions and blocked responses offline."""
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, PANEL, TERMS, cli, fixture
from contract_test import audit_skill


def check(pages, expected, product="ka-uri", redirect=False):
    replies = iter(pages)

    def respond(url, **kwargs):
        page = next(replies)
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", cli.BASE if redirect else url.removesuffix("/")

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=respond) as fetch:
        data = cli.lookup([product, "--json"])
        assert data.get("error", {}).get("code", 0) == expected, data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
        assert fetch.call_count == len(pages)
        return data


def checks():
    fixture()
    check([PAGE], 6, redirect=True)
    check([], 2, "missing")
    data = check([PAGE, TERMS], 0)
    assert data["meta"]["returned"] == 2 and not data["meta"]["partial"]
    assert "child ages" in data["meta"]["warnings"][-1]
    assert check([PAGE, TERMS], 0, "‘Kā–Uri’")["results"] == data["results"]
    assert check([PAGE, TERMS], 0, "Kā Uri Experiences")["results"] == data["results"]
    for title, product in (("Cream Trip", "day-in-the-bay"), ("Original Cream Trip", "day-in-the-bay"),
                           ("Day in the Bay: The Ultimate Bay of Islands Cruise", "day-in-the-bay"),
                           ("DAY IN THE BAY CRUISE - ORIGINAL CREAM TRIP", "day-in-the-bay"),
                           ("R Tucker Day Sail", "day-sail"), ("R Tucker Sundowner Sail", "sundowner"),
                           ("Cape Reinga and Ninety Mile Beach", "cape-reinga"),
                           ("CAPE REINGA & NINETY MILE BEACH", "cape-reinga"),
                           ("Kā Uri Experiences - Small Group Cape Reinga and 90 mile beach", "ka-uri"),
                           ("Hole in the Rock Dolphin Cruise incl. Island Stop", "hole-in-the-rock"),
                           ("Russell Mini Tour", "russell"), ("R Tucker Thompson Day Sail", "day-sail"),
                           ("Sundowner Sail", "sundowner"), ("R Tucker Thompson Sundowner Sail", "sundowner"),
                           ("Hole in the Rock Dolphin Cruise", "hole-in-the-rock")):
        assert cli.product_name(title) == product
    faq = ('<li class="c-expand-collapse__item js-expand-collapse">'
           '<h3 class="c-expand-collapse__item-heading">{}</h3>'
           '<div class="c-expand-collapse__item-body"><div class="o-body-text"><p>{}</p></div></div></li>')
    items = (faq.format("Where does it depart?", "Return ferry &amp; lunch included.")
             + faq.format("Is lunch included?", "<del>Yes</del>")
             + faq.format("What is a boat?", "Unrelated."))
    updated = check([PAGE.replace("</html>", items + "</html>"), TERMS], 0)
    assert updated["results"] == data["results"]
    meta = updated["meta"]
    assert meta["fare_faqs"] == [dict(question="Where does it depart?", answer="Return ferry & lunch included.")]
    assert meta["partial"] and meta["skipped_count"] == 0
    assert meta["skipped_faq_count"] == 1 and meta["skipped_faqs"] == ["Is lunch included?"]
    # A damaged question must never inherit the following item's answer.
    broken = faq.format("Is lunch included?", "").split('<div class=')[0]
    next_item = faq.format("Where does it depart?", "Russell")
    page = PAGE.replace("</html>", broken + next_item + "</html>")
    meta = check([page, TERMS], 0)["meta"]
    assert meta["skipped_faqs"] == ["Is lunch included?"]
    assert meta["fare_faqs"] == [dict(question="Where does it depart?", answer="Russell")]
    check([PAGE.replace("</html>", '<a REL = "next">More</a></html>')], 6)
    for old, new in (("$120", "$121"), ("$60", ""), ("$60", "<del>$60</del>"),
                     ("10-15 years", ""), ("Times", "changed"), ("5 HRS", ""),
                     ("7:30am", "17:88am"), ("7:00–", "8:70–"), ("North", "South")):
        bad = PAGE.replace(PANEL, PANEL.replace(old, new), 1)
        result = check([bad, TERMS], 0)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["results"] == data["results"][1:]
    for bad in ("", PAGE[:-15], PAGE.replace(PANEL, "", 1), PAGE.replace("10-15 years", ""),
                PAGE + '<a rel="next">More</a>', PAGE.replace("ka-uri-experiences", "russell")):
        check([bad], 6)
    check([PAGE, TERMS.replace("15%", "10%")], 6)
    check([cli.nzfetch.Blocked("403")], 4)
    check([PAGE, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert check([limited], 4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
