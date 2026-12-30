#!/usr/bin/env python3
"""Offline Board fee table checks."""
from datetime import datetime
from contextlib import redirect_stdout
from io import StringIO
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def offline(*args, page=PAGE, year=2026, final=cli.SOURCE_URL):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)), patch.object(
            cli.nztime, "now", return_value=datetime(year, 12, 23)):
        return cli.lookup([*args, "--json"])


def fixtures():
    intro = ("<section><p><strong>Payment</strong></p><p>Payments are made through "
             "the <a>Trade Login</a>.</p><p>Fees</p></section>")
    levy_note = ("<section><h2>What is the disciplinary and prosecution levy?</h2>"
                 "<p>The levy covers two areas:</p><ul><li>Discipline</li><li>Prosecution</li></ul></section>")
    page = PAGE.replace("<main>", "<main>" + intro + levy_note)
    m = offline("--section", "‘Rēnewal’", page=page)["meta"]
    assert m["payment"] == "Payments are made through the Trade Login."
    assert m["levy_explanation"] == "The levy covers two areas: Discipline Prosecution"
    assert not {"payment", "levy_explanation"}.intersection(offline("--section", "other", page=page)["meta"])
    stream = StringIO()
    with redirect_stdout(stream), patch.object(cli, "lookup", return_value=offline(page=page)):
        assert cli.main([]) == 0
    assert m["payment"] in stream.getvalue() and m["levy_explanation"] in stream.getvalue()
    hidden = page.replace("<section><p>", "<section hidden><p>").replace("<ul>", "<ul hidden>")
    assert not {"payment", "levy_explanation"}.intersection(offline(page=hidden)["meta"])
    for style in ("display : none", "visibility: hidden"):
        hidden = page.replace("<p>Payments", f'<p style="{style}">Payments')
        assert "payment" not in offline(page=hidden)["meta"]
    extra = page.replace("</ul>", "</ul><p>More links</p><ul><li>Unrelated</li></ul>")
    assert offline(page=extra)["meta"]["levy_explanation"] == m["levy_explanation"]
    hidden = PAGE.replace("<p>Two</p>", '<p style="display&#58;none">Two</p>')
    assert offline(page=hidden)["meta"]["skipped"] == ["renewal table 3 data row 2"]
    assert offline(final=cli.SOURCE_URL + "/")["results"]
    assert offline(final=cli.SOURCE_URL + "/other")["error"]["code"] == 6
    assert offline(page="")["error"]["code"] == 6
    m = offline()["meta"]
    assert m["latest_data"] == "2026-04-01" and m["returned"] == m["total"] == 21
    assert "Provisional licence" in m["warnings"][0] and m["partial"] and not m["skipped"]

    def tables(key):
        result, = offline("--section", key)["results"]
        return [b["rows"] for b in result["blocks"] if "rows" in b]

    first, combined = tables("registration")
    assert first[0]["fee"] == "$350.00" and combined[-1]["fee"] == "$725.00"
    _, levy, examples = tables("renewal")
    assert levy[-1] == dict(label="Prosecution component", fee="$65.00")
    assert examples[1] == dict(label="Two", fee="$475.00")
    assert tables("other")[0][2]["fee"] == "Full cost recovery Initial fee: $4,490.00 (per trade)"
    assert tables("endorsement")[0][-1]["fee"] == "$2,260"


def hostile():
    assert offline("--section", "none")["error"]["code"] == 2
    assert "year old" in offline(year=2028)["meta"]["warnings"][0]
    for bad in (PAGE[:-10], PAGE.replace("</table>", "", 1), PAGE.replace("incl GST", "excl GST", 1),
                '<head><link rel="next" href="?page=2"></head>' + PAGE,
                PAGE.replace("1 April 2026", "<del>1 April 2026</del>"),
                PAGE.replace("</main>", '<a rel = "next" href="?page=2">More</a></main>'),
                PAGE.replace("<p>The fees", "<p hidden>The fees"),
                PAGE.replace("once per year", ""), PAGE.replace("1 April 2026", "1 April 2027"),
                PAGE.replace("*Payable to", ""), PAGE.replace("</main>", "Next page</main>"), "blocked"):
        result = offline(page=bad)
        assert not result["results"] and result["error"]["code"] == 6
    for bad in ("", "<del>$450.00</del>$475.00", "$4.75.00", "$475.00 $40", "�"):
        partial = offline("--section", "renewal", page=PAGE.replace("$475.00", bad))
        m = partial["meta"]
        assert m["skipped"] == ["renewal table 3 data row 2 (Two)"] and m["partial"]
        assert m["returned"] == 8 and m["total"] == 9
    for tag in ("table", "section"):
        page = PAGE.replace(f"<{tag}>", f"<{tag} hidden>", 1)
        result = offline(page=page)
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == (1 if tag == "table" else 5)
        assert not result.get("error") and len(result["results"]) >= 3
        assert offline("--section", "registration", page=page)["meta"].get("returned", 0) <= 4
    no_levy = re.sub(r"<tr><td><p>Disciplinary and prosecution levy.*?</tr>", "", PAGE, count=1)
    assert offline("--section", "registration", page=no_levy)["meta"]["partial"]
    for page in (re.sub(r"<tr><td><p>Disciplinary and prosecution levy.*?</tr>", "", PAGE),
                 PAGE.replace("$4.50", ""), PAGE.replace("physical copy", "copy")):
        m = offline("--section", "renewal", page=page)["meta"]
        assert m["partial"] and m["warnings"] and m["returned"] >= 7
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.lookup([])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
