#!/usr/bin/env python3
"""Offline fare dates, labels and error checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NEWS, NOW, check_fixture
from contract_test import audit_skill


def invoke(mode="current", code=0, page=SAMPLE, article=NEWS, now=NOW, redirect=None, human=False):
    output = io.StringIO()

    def response(url, **kwargs):
        value = page if url == cli.URL else article
        if isinstance(value, Exception):
            raise value
        final_url = cli.BASE if redirect == ("current" if url == cli.URL else "announced") else url
        return value.encode(), "text/html", final_url

    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", side_effect=response) as fetch, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        result = cli.main([mode] if human else [mode, "--json"])
    if human:
        assert result == code
        return output.getvalue()
    data = json.loads(output.getvalue())
    assert result == code and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"])
        assert fetch.call_count == (2 if mode == "announced" else 1)
    return data


def check_partial():
    for old, new, name in (("$6.00", "", "Standard"), ("$5", "$5+", "Child"),
                           ("$6.00</td></tr>", "$6.00</td>", "Standard"),
                           ("Youth fare", "Y�uth fare", "Y�uth"), ("Youth fare", "Guest", "Guest"),
                           ("$2</td><td>$3", "$2</td><td>?", "Youth")):
        data = invoke(page=SAMPLE.replace(old, new, 1))
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 9
        assert name in meta["skipped"][0] and "fares" in meta["skipped"][0]
    missing = invoke(page="\n".join(line for line in SAMPLE.splitlines() if "Youth fare" not in line))
    assert missing["meta"]["skipped"] == ["fares missing Youth"]
    duplicate = invoke(page=SAMPLE.replace("Youth fare", "Child fare"))
    assert duplicate["meta"]["skipped_count"] == 2
    assert all(r["table"] != "fares" or "Child" not in r["fare_type"] for r in duplicate["results"])
    caps = invoke(page=SAMPLE.replace("<td>Standard</td>", "<td>Standard</td><td></td>"))
    assert "caps" in caps["meta"]["skipped"][0] and caps["meta"]["returned"] == 9
    news = invoke("announced", article=NEWS.replace("$4", "unknown"))
    assert news["meta"]["returned"] == 4 and "Standard" in news["meta"]["skipped"][0]
    invoke(code=6, page=SAMPLE.replace("$", "?"))
    invoke(code=6, redirect="current")
    invoke("announced", code=6, redirect="announced")


def check_notes():
    page = SAMPLE.replace("</html>", '<h2>Accessing Motu Move concession fares</h2>'
                          '<p>More than one concession? Automatic selection.</p></html>')
    meta = invoke(page=page)["meta"]
    assert meta["concession_notes"] == ["More than one concession? Automatic selection."]
    assert not meta["partial"] and meta["skipped_count"] == 0
    article = NEWS.replace("</article>", "<p>Other changes to transfers. One-way only.</p></article>")
    assert invoke("announced", article=article)["meta"]["transfer_notes"] == [
        "Other changes to transfers. One-way only."]
    text = invoke(page=page.replace("$6.00", "?"), human=True)
    assert "partial tables" in text and "Skipped 1 fares #2 Standard" in text and "Automatic selection" in text
    assert "One-way only" in invoke("announced", article=article, human=True)
    rows = invoke(page=SAMPLE.replace("Youth fare", "‘Yōuth’—fare"))["results"]
    assert rows[1]["fare_type"] == "‘Yōuth’—fare"


def check_layout():
    page2 = '<link REL = "alternate next" href="?page=2">'
    invoke(code=6, page=SAMPLE.replace("</html>", page2 + "</html>"))
    invoke("announced", 6, article=NEWS.replace("</html>", page2 + "</html>"))
    invoke(code=6, page=SAMPLE.replace('<th colspan="2">Metro fares</th><th>Bus',
                                       '<th>Metro fares</th><th colspan="2">Bus'))
    for changed in ('<td>Standard Metro fare</td><td colspan="2">$1.00',
                    '<td colspan="2">Standard Metro fare</td><td><del>$1.00</del>',
                    '<td colspan="2">Standard Metro fare</td><td hidden>$1.00'):
        page = SAMPLE.replace('<td colspan="2">Standard Metro fare</td><td>$1.00', changed)
        doc = invoke(page=page)
        assert doc["meta"]["skipped"] == ["fares #2 Standard Metro fare"]
        assert doc["meta"]["returned"] == 9
    doc = invoke("announced", article=NEWS.replace("<td>$4", "<td colspan='2'>$4"))
    assert doc["meta"]["returned"] == 4 and doc["meta"]["partial"]
    hidden = SAMPLE.replace("<tr><td>Standard", "<tr hidden><td>Standard")
    assert invoke(page=hidden)["meta"]["skipped"] == ["caps #2 Standard"]
    invoke(code=6, page=SAMPLE.replace("<td>Standard", "<td ROWSPAN=2>Standard"))


def checks():
    check_layout()
    check_partial()
    check_notes()
    check_fixture()
    assert invoke()["meta"]["notice"]["planned_from"] == "2026-03-12"
    assert invoke("announced")["meta"]["latest_data"] == "2026-02-03"
    invoke("unknown", 2)
    invoke(code=6, now=datetime(2026, 3, 12))
    no_notice = "\n".join(line for line in SAMPLE.splitlines() if "/news/" not in line)
    assert invoke(page=no_notice)["meta"]["notice"] is None
    invoke("announced", 2, page=no_notice)
    invoke(code=6, page="")
    for old, new in (("same card", "card"), ("Weekdays", "Hours"),
                     ("Bus weekly", "Bus daily"), ("/news/", "https://test/"),
                     ("</html>", ""), ("</html>", '<a rel="next">next</a></html>')):
        invoke(code=6, page=SAMPLE.replace(old, new))
    for old, new in (("3/2/2026", "3/2/2027"), ("12 March", "14 March"), ("two zone", "three zone"),
                     ("Airport", "Other"), ("tag on and off", "")):
        invoke("announced", 6, article=NEWS.replace(old, new))
    invoke(code=4, page=cli.nzfetch.Blocked("403"))
    invoke("announced", 5, article=cli.nzfetch.FetchError("timeout"))
    data = invoke(code=4, page=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("fare and cap labels, linked changes, transition date and network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
