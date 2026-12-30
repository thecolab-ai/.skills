#!/usr/bin/env python3
"""Exercise multi-column headings, conflicting summaries and dated advisory rows."""
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, NOTICE, cli, fixture, run
from contract_test import audit_skill


def check_redirects():
    for final, code in ((cli.NOTICE + "/", 0), (cli.URL, 6)):
        replies = [(PAGE.encode(), "text/html", cli.URL), (NOTICE.encode(), "text/html", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code


def check_details():
    for attrs in ('aria-hidden="false"', 'class="overflow-hidden"'):
        wrapped = PAGE.replace("<p>eGates are at", f"<div {attrs}><p>eGates are at")
        assert run(wrapped.replace("travellers.</p>", "travellers.</p></div>"))["meta"]["returned"] == 11
    outage = "<h2>Scheduled maintenance</h2>"
    run(outage + PAGE, expected=6)
    run(notice=outage + NOTICE, expected=6)
    explanation = ("<p>Your New Zealand Traveller Declaration will be automatically checked:</p>"
                   "<ul><li>when you scan your passport at the eGate, or</li>"
                   "<li>when a border officer checks your passport.</li></ul>"
                   "<p>You do not need to print anything out.&nbsp;</p>")
    page = PAGE.replace("</html>", explanation + "</html>")
    schedule = "eGates are being replaced across the country through to April 2028."
    pending = ("Information on eGate replacements happening at Example Airport (Arrivals) "
               "will be published as Customs website Important Notices in 2027.")
    notice = NOTICE.replace("</html>", f"<p>{schedule}</p><p>{pending}</p></html>")
    meta = run(page, notice)["meta"]
    assert meta["advisory_context"] == {"national_schedule": schedule, "future_notices": pending}
    assert "No printout" in meta["conditions"]["declaration_check"] and meta["skipped_count"] == 0
    hidden = run(page.replace("<p>You do", "<p hidden>You do"), notice.replace("<p>eGates", "<p hidden>eGates"))["meta"]
    assert "declaration_check" not in hidden["conditions"] and "national_schedule" not in hidden["advisory_context"]
    hidden_page = PAGE.replace("</html>", f"<section hidden><div>{explanation}</div></section></html>")
    hidden_notice = notice.replace(f"<p>{schedule}</p>", f'<div style="display:none"><p>{schedule}</p></div>')
    nested = run(hidden_page, hidden_notice)["meta"]
    assert "declaration_check" not in nested["conditions"]
    assert nested["advisory_context"] == {"future_notices": pending}
    hidden_list = run(page.replace("<ul><li>when", "<ul hidden><li>when"))["meta"]
    assert "declaration_check" not in hidden_list["conditions"]
    # A decomposed macron must participate in duplicate detection too.
    names = PAGE.replace("Hong Kong", "Ho\u0304ng Kong</li><li>Hong Kong")
    assert run(names)["meta"]["returned"] == 10
    period = "Late‑January — mid‑March 2027"
    meta = run(notice=NOTICE.replace("Late-January – mid-March 2027", period))["meta"]
    assert meta["replacements"][0]["approximate_period"] == period and not meta["partial"]
    names = PAGE.replace("Hong Kong", "Hōng–K’ong</li><li>Hong Kong")
    meta = run(names)["meta"]
    assert meta["skipped_count"] == 2 and meta["returned"] == 10
    assert "Duplicate East Asia / Hōng–K’ong" in meta["skipped"]


if __name__ == "__main__":
    check_redirects()
    check_details()
    report = audit_skill(ROOT)
    fixture()
    import re
    before, middle = PAGE.split("<h2>Who can use eGates</h2>")
    group, after = middle.split("<h2>Using eGates</h2>")
    blank = PAGE.replace(group, re.sub("<li>.*?</li>", "", group))
    hidden = NOTICE.replace("<table", "<template><table").replace("</table>", "</table></template>")
    meta = run(notice=hidden)["meta"]
    assert meta["partial"] and not meta["replacements"]
    run(blank, expected=6)
    meta = run(notice=re.sub("<tr><td>.*?</tr>", "", NOTICE, flags=re.S))["meta"]
    assert meta["partial"] and meta["replacement_rows"] is None and "Replacement table" in meta["skipped"]
    run(blank.replace("<h3>Africa</h3>", ""), expected=6)
    for arg in ("Atlantis", "--passport", "--page", "--limit", "--js"):
        run(args=[arg], expected=2)
    for page in ("", PAGE[:-10], PAGE * 2, PAGE + "<a rel='next'>", NOTICE, PAGE.replace("12 years", "10 years", 1),
                 PAGE.replace("2025", "2030"), PAGE.replace("Who can use", ""), PAGE.replace("boarding pass", ""),
                 PAGE.replace("New Zealand Traveller Declaration", ""), PAGE.replace(cli.PATH, "")):
        run(page, expected=6)
    for notice in ("", NOTICE.replace("2026", "2030"), NOTICE + "<link rel=next>", PAGE):
        run(notice=notice, expected=6)
    for replacement in ("<li hidden>Australia</li>", "<li>Au�tralia</li>", "<li></li>", "<li><s>Australia</s></li>",
                        "<li>Australia</li><li>Australia</li>"):
        data = run(PAGE.replace("<li>Australia</li>", replacement))
        assert data["meta"]["partial"] and data["meta"]["returned"] == 10
        assert data["results"][0]["issuer"] == "New Zealand"
    for old, new, location in (
            ("<li>Vatican City</li></ul>", "<li>Spain</li></ul><p>Vatican City</p>", "Europe list 3"),
            ("<li>Italy</li></ul>", "<li>Rome</li></ul><p>Italy</p>", "Europe list 2"),
            ("<li>Australia</li>", "<p>Australia</p><li>Fiji</li>", "Oceania list 1"),
            ("<h3>Africa</h3>", "<h3>Africa</h3><p>Country</p>", "Africa heading")):
        meta = run(PAGE.replace(old, new))["meta"]
        assert meta["partial"] and meta["returned"] == 11 and location in str(meta["skipped"])
    for old, new in (("<ul><li>Italy</li></ul>", ""), ("<h3>Africa</h3>", ""), ("<h3>Europe", "<h3 hidden>Europe"),
                     ("<ul><li>Chile", "<ul style='display:none'><li>Chile")):
        data = run(PAGE.replace(old, new))
        assert data["meta"]["partial"] and data["meta"]["returned"] < 11
        assert all(r["region"] == "Europe" for r in data["results"] if r["issuer"] in ("Andorra", "Italy"))
    for old, new in (("November", "Never"), ("Booths only", ""), ("Departures", ""), ("<tr><td>Christchurch", "<tr hidden><td>Christchurch")):
        meta = run(notice=NOTICE.replace(old, new, 1))["meta"]
        assert meta["partial"] and len(meta["replacements"]) == 1 and meta["returned"] == 11
    assert run(notice=NOTICE.replace("Location", "Date"))["meta"]["partial"]
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(notice=exc, expected=code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
