#!/usr/bin/env python3
"""Check local table parsing, ambiguity, filtering and failures."""
import re
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture, page


def invoke(code=0, route="mandorah", args=(), source=None, error=None, final=None):
    out = io.StringIO()
    data = page(route) if source is None else source
    reply = (data.encode(), "text/html", final or cli.URLS.get(route))
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=error), redirect_stdout(out):
        assert cli.main([route, *args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(final=cli.URLS["mandorah"].rstrip("/"))["meta"]["returned"] == 6
    invoke(6, final=cli.URLS["groote"])
    assert invoke(args=["--from", "MANDORAH"])["results"][1]["departure"] == "12:55 pm"
    assert invoke(route="groote", args=["--from", "Numbulwar"])["meta"]["returned"] == 1
    for name in ("", "Numbulwar", "Bay", "Bickerton"):
        invoke(2, args=["--from", name])
    a, b = page("mandorah"), page("groote")
    assert invoke(source=a.replace("Mon - Fri*", "Mon–Fri*"))["results"][0]["day_label"] == "Mon–Fri*"
    for name in ("Darwin", "Darwin (Cullen Bay)", "“Cūllen—Bay”"):
        doc = invoke(route="Māndorah", source=a, final=cli.URLS["mandorah"], args=["--from", name])
        assert doc["meta"]["origin"] == "Cullen Bay" and len(doc["results"]) == 3
    for name, port in (("Groote", "Groote Eylandt"), ("Bickerton", "Bickerton Island")):
        assert invoke(route="groote", args=["--from", name])["meta"]["origin"] == port
    invoke(2, route="groote", args=["--from", "Darwin"])
    duration = "A 17-minute journey from Cullen Bay to Mandorah."
    faq = a.replace("</main>", f"<p>{duration} A longer drive.</p></main>")
    doc = invoke(source=faq)
    assert doc["meta"]["conditions"] == [duration] and all(r["arrival"] is None for r in doc["results"])
    assert not invoke(source=a)["meta"]["conditions"]
    assert not invoke(source=faq.replace(duration, f"<del>{duration}</del>"))["meta"]["conditions"]
    invoke(6, source=a + '<a rel = "next">2</a>')
    assert "6:61" in invoke(source=a.replace("6:40", "6:61"))["meta"]["skipped"][0]
    empty = re.sub(r"<tr><td>.*?</tr>", "", a)
    invoke(6, source=empty)
    mixed = re.sub(r"<tr><td>1:05pm.*?</tr>", "", b)
    partial = invoke(route="groote", source=mixed)
    assert partial["meta"]["partial"] and "Other Days" in partial["meta"]["warning"]
    assert len(partial["results"]) == 2
    assert invoke(route="groote", args=("--from", "Bickerton Island"), source=mixed)["results"] == partial["results"][1:]
    invoke(6, route="groote", source=mixed.replace("</table>", "Unavailable</table>"))
    invoke(6, route="groote", args=("--from", "Numbulwar"), source=mixed)
    for bad in (empty.replace("</table>", "Unavailable</table>"), a.replace("<tr><td>", "<row><td>"),
                empty.replace("Depart Cullen", "Other"), a[:-12], "", a.replace("2026-", "2099-"), a.replace("Depart Cullen", "Arrive Cullen"),
                a.replace("<table>", '<a rel="next"><table>')):
        invoke(6, source=bad)
    assert invoke(source=a.replace("2026-", "2020-"))["meta"]["page_over_year_old"]
    for old, new in (("6:40", "6:61"), ("Daily", "Daily�"), ("12:55 pm", "<s>12:55 pm</s>"),
                     ("6:15 am", ""), ("Mon - Fri*", "Mon Fri*"),
                     ("<tr><td>Daily", '<tr style="text-decoration:line-through"><td>Daily')):
        m = invoke(source=a.replace(old, new))["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 4 and m["skipped"]
    for old, new in (("11:10am", "15:30"), ("<td>1:05pm</td>", ""), ("9:10am", "�")):
        m = invoke(route="groote", source=b.replace(old, new))["meta"]
        assert m["partial"] and m["returned"] == 2
    invoke(6, "groote", source=b.replace("public holidays", "unknown"))
    invoke(6, "groote", source=b.replace("Does not operate", "<del>Does not operate</del>"))
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
