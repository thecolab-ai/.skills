#!/usr/bin/env python3
"""Test incomplete rates, lost qualifiers and unusable upstream responses."""
from contextlib import redirect_stdout
import io
import json
import re

from smoke_test import ROOT, PAGE, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    for arg in ("air", "--levy", "--page", "--limit", "--js"):
        run(args=[arg], expected=2)
    with redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--unknown", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE * 2, PAGE + "<a rel='next'>", PAGE.replace("2025", "2030"),
                 PAGE.replace("do not include", "include"), PAGE.replace("most", "all"),
                 PAGE.replace("1 July", "3 July"), PAGE.replace("30 June", "31 June"),
                 PAGE.replace("<h2>Levy", "<h2 hidden>Levy"), PAGE.replace("Nil", "unknown").replace("NZ$", "")):
        run(page, expected=6)
    before, after = PAGE.rsplit("</table>", 1)
    for change in ("Rates from 1 July 2027 include GST.", "Rates only valid until 31 July 2027."):
        run(before + "</table><p>" + change + "</p>" + after, expected=6)
    run(PAGE.replace("New Zealand Gazette", "other notice"), expected=6)
    for old, new in (("NZ$13.04", "$13.04"), ("NZ$13.04", "NZ$13.4"), ("Nil", ""),
                     ("NZ$25.07", "NZ$25.08"), ("NZ$12.03", "<s>NZ$12.03</s>"),
                     ("NZ$13.04", "NZ$13.0�"), ("NZ$13.04", "<!--NZ$13.04-->"),
                     ("air or private boat", "air"), ("<td>", "<td style='display:none'>"),
                     ("<td>", "<th scope='row'>")):
        m = run(PAGE.replace(old, new, 1))["meta"]
        assert m["partial"] and m["returned"] == 7 and "row" in str(m["skipped"])
    for old, new in (("Customs levy", "Price"), ("<tbody>", "<tbody hidden>"),
                     ("table-wrapper", "hidden"), ("<table ", "<table hidden ")):
        m = run(PAGE.replace(old, new, 1))["meta"]
        assert m["partial"] and m["returned"] == 4
    first = re.search(r"<tr><td>.*?</tr>", PAGE)[0]
    for replacement in ("", first * 2):
        m = run(PAGE.replace(first, replacement))["meta"]
        assert m["partial"] and m["returned"] == 7 and "Arriving by air" in str(m["skipped"])
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(exc, code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
