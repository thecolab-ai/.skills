#!/usr/bin/env python3
"""Exercise the shuttle table offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture


def invoke(code, args=(), body=SAMPLE, final=cli.URL):
    out = io.StringIO()
    reply = body if isinstance(body, Exception) else (body.encode(), "text/html", final)
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    data = invoke(0, ["--location", "kAkA", "--region", "exam"])
    assert data["meta"]["total"] == 5 and data["meta"]["returned"] == 1
    assert data["results"][0]["location"] == "Kākā" and not data["meta"]["partial"]
    assert "latest_data" not in data["meta"]
    for args in (["--location", "  "], ["--region", "unknown"], ["--page", "2"],
                 ["--location", "island", "--region", "west"]):
        invoke(2, args)
    for old, new in (("Contact", "Other"), ("</html>", ""), ("</body>", '<link rel="next">'),
                     ('colspan="2"', 'colspan="3"'), ("</td>", ""), ("Our phone", "Bus")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    invoke(6, body="")
    invoke(6, final=cli.URL + "other/")
    # A withdrawn row must not provide a current booking number.
    hidden = SAMPLE.replace("<tr>\n", "<tr hidden>\n", 1)
    invoke(6, ["--location", "kaka"], hidden)
    invoke(6, body=SAMPLE + '<a href="?page=2" rel="nofollow next">Next</a>')
    data = invoke(0, body=SAMPLE.replace("0800 000 001", "TBC"))
    assert data["meta"]["partial"] and data["results"][0]["regional_phone"] is None
    assert data["results"][-1]["regional_phone"] == "0800 000 0002"
    missing = SAMPLE.replace("Kākā", "�")
    assert invoke(0, body=missing)["meta"]["skipped_count"] == 1
    invoke(6, ["--location", "kaka"], missing)
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


def check_details():
    extra = """<p>We pick you up from your home or nearby and bring you home.</p>
    <p>Some of our shuttles offer wheelchair access.</p>
    <dt>When are shuttles available? </dt><dd><p>Weekdays depending on volunteers.</p></dd>
    <dt>Can I book regular trips? </dt><dd><p>Yes for repeat appointments.</p></dd>
    <dt>Who pays for the service? </dt><dd><p>Passenger <span>koha</span> and donations.</p></dd>"""
    page = SAMPLE.replace("</body>", extra + "</body>")
    notes = invoke(0, ["--location", "Kā’kā"], page)["meta"]["service_notes"]
    assert notes["accessibility"].startswith("Some") and "nearby" in notes["return_trip"]
    assert "volunteers" in notes["service_days"] and "repeat" in notes["repeat_trips"]
    assert notes["funding"] == "Passenger koha and donations."
    for opening, closing in [("<div hidden><div>", "</div></div>"), ("<template>", "</template>"),
                             ("<script>", "</script>")]:
        hidden = page.replace(extra, opening + extra + closing)
        assert not invoke(0, body=hidden)["meta"]["service_notes"]
        directory = SAMPLE.replace("<table ", opening + "<table ").replace("</table>", "</table>" + closing)
        invoke(6, body=directory)
    assert "funding" not in invoke(0, body=page.replace("<p>Passenger", "<p hidden>Passenger"))["meta"]["service_notes"]
    for bad in (SAMPLE.replace("<tr>\n", "<tr hidden>\n", 1),
                SAMPLE.replace("<td><p>0800 000 001</p><p>&nbsp;</p></td>", ""),
                SAMPLE.replace("Kākā", "<del>Kākā</del>")):
        data = invoke(0, body=bad)
        assert data["meta"]["skipped_count"] == 1 and "row 1" in data["meta"]["skipped"][0]
        assert [row["location"] for row in data["results"]] == ["West Ridge"]
        invoke(6, ["--location", "kaka"], bad)
    invoke(6, body=SAMPLE.replace("<table ", "<table hidden "))
    invoke(6, body=SAMPLE.replace("<p>Our phone", "<p hidden>Our phone"))
    invoke(6, body="<!--" + SAMPLE + "-->")


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

def check_empty():
    import re
    empty = re.sub(r"<tr>\n.*?</tr>", "", SAMPLE, flags=re.S)
    invoke(6, body=empty)
    invoke(6, ["--location", "kaka"], empty)
    invoke(6, body=SAMPLE.replace("<tr>\n", "<div>\n"))
    invoke(6, body=SAMPLE.replace("</html>", "<a rel=next></a></html>"))


if __name__ == "__main__":
    check_details()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
