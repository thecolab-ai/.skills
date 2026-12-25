#!/usr/bin/env python3
"""Exercise expiry, incomplete fares and passenger conditions offline."""
import json

from smoke_test import ROOT, TERMS, FAQ, IND, FAMILY, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    for arg in ("combo", "shuttle", "--page", "--limit", "--js"):
        run(args=[arg], expected=2)
    for page in ("", IND[:-10], IND * 2, IND + "<a rel='next'>", IND.replace("</html>", "<a href='?p=2'>Next</a></html>"),
                 FAMILY):
        run(ind=page, expected=6)
    for token in ("New Zealand", "forfeited"):
        run(terms=TERMS.replace(token, f"<del>{token}</del>"), expected=6)
    for token in ("16+", "5–15", "1.3", "at check-in", "40 minutes", "25 minutes", "selected", "Christmas Day"):
        run(faq=FAQ.replace(token, f"<span hidden>{token}</span>"), expected=6)
    for phrase in ("40 minutes before your ride time", "40 minutes before your ride.",
                   "40 minutes before your booked time", "25 minutes before your ride time", "25 minutes before."):
        run(faq=FAQ.replace(phrase, "60" + phrase[2:], 1), expected=6)
    run(faq=FAQ.replace("21 Shotover Street,", "24 Shotover Street,"), expected=6)
    run(faq=FAQ.replace("4 Arthurs Point Road", "5 Arthurs Point Road", 1), expected=6)
    adult = next(line for line in IND.splitlines() if "$189" in line)
    for replacement in ("", adult + adult.replace("189", "149"), adult.replace("Adult", ""),
                        adult.replace("<tr>", "<tr hidden>"), adult.replace("td>", "th>"),
                        adult.replace("$189", "<s>$189</s>"), adult.replace("189", "18�"),
                        adult.replace("$189", ""), adult.replace("</td>", "</td><td>more</td>")):
        data = run(ind=IND.replace(adult, replacement))
        assert data["meta"]["partial"] and data["meta"]["prices_returned"] == 2
        assert data["results"][0]["prices_nzd"] == {"Child": "99"}
    child = next(line for line in IND.splitlines() if "$99" in line)
    for attr in ('hidden', 'style="display:none"', 'style="visibility:hidden"', 'aria-hidden="true"'):
        for rows, remaining in (((adult,), {"Child": "99"}), ((child,), {"Adult": "189"}), ((adult, child), {})):
            page = IND
            for row in (adult, child):
                tag = f"<tbody {attr}>" if row in rows else "<tbody>"
                page = page.replace(row, tag + row + "</tbody>")
            doc = run(ind=page)
            assert doc["meta"]["partial"] and doc["results"][0]["prices_nzd"] == remaining
            assert doc["meta"]["prices_returned"] == 1 + len(remaining)
    group = adult + "\n" + child
    assert run(ind=IND.replace(group, "<tbody hidden>" + group + "</tbody>"))["meta"]["prices_returned"] == 1
    for old, new in (("<table ", "<table hidden "), ("2027", "2026"), ("2027", "soon"),
                     ("5-15yrs", "6-15yrs"), ("<p>", "<p hidden>"), ("<h3>", "<h3 hidden>")):
        data = run(family=FAMILY.replace(old, new, 1))
        assert data["meta"]["partial"] and data["meta"]["prices_returned"] == 2
        assert not data["results"][1]["prices_nzd"]
    assert run(family=FAMILY.replace("3pm", "2pm"))["meta"]["ordinary_trip_details"] is None
    assert run(ind=IND.replace("25min", "5min"))["meta"]["partial"]
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(ind=exc, expected=code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
