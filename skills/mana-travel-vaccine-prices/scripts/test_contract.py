#!/usr/bin/env python3
"""Offline checks for dose pricing, appointment ranges and partial data."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, HTML, page, fixture
from contract_test import audit_skill


def invoke(code, *args, doc=None, final=cli.API):
    out = io.StringIO()
    reply = doc if isinstance(doc, Exception) else (
        json.dumps(page() if doc is None else doc).encode(), "application/json", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    conflicting = b'{"status":"draft",' + json.dumps(page()).encode()[1:]

    def conflicting_reply(url, **kw):
        return conflicting, "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=conflicting_reply):
        result = cli.lookup([])
    assert result.get("error", {}).get("code") == 6 and not result["results"]

    fixture()
    invoke(6, final=cli.URL)
    invoke(6, final=cli.API.split("?")[0])
    all_rows = invoke(0, final=cli.API.replace(",", "%2C"))
    assert all_rows["meta"]["page_over_year_old"] and all_rows["meta"]["effective_date"] is None
    assert all_rows["meta"]["total"] == 2 and not all_rows["meta"]["partial"]
    damaged = json.dumps(page()).encode().replace(b"$61.00", b"$6\xff.00")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged, "application/json", cli.API)):
        partial = cli.lookup([])
        assert partial["results"] == all_rows["results"][1:] and partial["meta"]["partial"]
        assert cli.lookup(["--search", "adult"])["error"]["code"] == 6
    assert invoke(0, "--search", "JUNIOR")["results"] == all_rows["results"][1:]
    assert invoke(0, "--search", "sample")["meta"]["returned"] == 2
    names = HTML.replace("Example A &#038; B (adult)", "Japanese Encephalitis").replace(
        "Example A &#038; B (junior) *", "Japanese Enchepalitis")
    for query in ("‘Japanese–Encephalitis’", "Enchepalitis"):
        rows = invoke(0, "--search", query, doc=page(names))["results"]
        assert [r["disease"] for r in rows] == ["Japanese Encephalitis *", "Japanese Enchepalitis"]
    names = names.replace("Japanese Encephalitis", "Diphtheria, Tetanus, Pertussis").replace(
        "Japanese Enchepalitis", "Dip, Tet, Pertussis, and Polio")
    for query in ("tetanus", "diphtheria"):
        assert invoke(0, "--search", query, doc=page(names))["meta"]["returned"] == 2
    names = HTML.replace("Example A &#038; B (adult)", "Hepatitis B").replace("Example", "Hepatitis")
    for query in ("Hep–B", "hepatitis B"):
        assert invoke(0, "--search", query, doc=page(names))["meta"]["returned"] == 2
    assert invoke(0, "--search", "hep a", doc=page(names))["meta"]["returned"] == 1
    for query in ("Hep A/B", "Hep A + B", "hepatitis A and B"):
        assert invoke(0, "--search", query, doc=page(names))["results"][0]["price_per_dose"] == "$41.50"
    terms = ("<p>all travelers are charged equally whether registered patients of MMC or not.</p>"
             "<p>change your mind, change your itinerary, or receive your travel advice and vaccinations elsewhere"
             "<br /><strong>Please be aware that you may incur a small admin fee at this time.</strong></p>")
    notes = invoke(0, doc=page(terms + HTML))["meta"]["pricing_notes"]
    assert len(notes) == 2 and "equal charges" in notes[0] and "administration fee" in notes[1]
    assert not invoke(0, doc=page("<!--" + terms + "-->" + HTML))["meta"]["pricing_notes"]
    negated = terms.replace("all travelers", "Not all travelers")
    assert invoke(0, doc=page(negated + HTML))["meta"]["pricing_notes"] == notes[1:]
    assert invoke(0, doc=page("<!-- <table> -->" + terms + HTML))["meta"]["pricing_notes"] == notes
    duplicate = HTML.replace("junior", "adult").replace("$61.00", "TBC")
    invoke(6, doc=page(duplicate))
    for args in (["--page", "2"], ["--search", " "], ["--search", "absent"]):
        invoke(2, *args)
    for doc in ({}, page(""), dict(page(), status="draft"), dict(page(), link="wrong"),
                dict(page(), modified_gmt="2999-01-01T00:00:00"),
                dict(page(), content=dict(protected=True, rendered=HTML))):
        invoke(6, doc=doc)
    for old, new in (("Price per dose", "Price"), ("single dose", "course"), ("$80", "$170"),
                     ("$250", "TBC"), ("</table>", ""), ("<table>", "<div hidden><table>"),
                     ("<table>", '<a rel="next">Next</a><table>')):
        invoke(6, doc=page(HTML.replace(old, new)))
    for value in ("", "TBC", "<del>$61.00</del>", "$0.00", "$6&#xfffd;.00"):
        damaged = page(HTML.replace("$61.00", value))
        data = invoke(0, doc=damaged)
        assert data["results"] == all_rows["results"][1:]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "adult" in data["meta"]["skipped"][0]
        invoke(6, "--search", "adult", doc=damaged)
    invoke(6, doc=page(HTML.replace("junior", "adult")))
    invoke(4, doc=cli.nzfetch.Blocked("403"))
    assert invoke(4, doc=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"
    invoke(5, doc=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    import re
    header_only = re.sub(r"(</tr>).*?</tbody>", r"\1</tbody>", HTML, flags=re.S)
    invoke(6, doc=page(header_only))
    invoke(6, doc=page(header_only.replace("</tbody>", "Unable to load</tbody>")))
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
