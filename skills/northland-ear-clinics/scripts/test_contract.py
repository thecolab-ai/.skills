#!/usr/bin/env python3
"""Offline failure checks for Northland clinics."""
import json
import subprocess
import sys

import cli
from smoke_test import ROOT, PAGE, fixtures, sample
from contract_test import run_contract_test


def tests():
    assert sample(page=PAGE.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>'))["error"]["code"] == 6
    assert sample(page=PAGE.replace("</html>", '<link rel="next-door" href="?start=10"></html>'))["results"]
    fixtures()
    services = ("<p>Services provided for ages 6 months to 18 years include:</p>"
                "<ul><li>Example checks</li><li>Education.</li></ul>")
    page = PAGE.replace("<p>School notices", services + "<p>School notices")
    notes = sample(page=page)["meta"]["notes"]
    assert notes[1] == "Services provided for ages 6 months to 18 years include: Example checks, Education."
    styled_services = page.replace("<p>Services", '<p class="lead">Services')
    assert sample(page=styled_services)["meta"]["notes"] == notes
    exception = PAGE.replace("Monday 11 January (9am to 1:30pm)", "Monday 29 February (ends 1pm)")
    assert sample(page=exception)["results"][0]["date_lines"][0] == "Monday 29 February (ends 1pm)"
    assert sample(page=page.replace("<p>Services", "<p hidden>Services"))["error"]["code"] == 6
    assert sample(page=page.replace("<li>Education", "<li hidden>Education"))["error"]["code"] == 6
    assert sample(page=page.replace("</li></ul>", "</li>", 1))["error"]["code"] == 6
    for query in ("drop–in", "DROP INS", "drop-in clinic"):
        assert [r["clinic"] for r in sample("--find", query)["results"]] == ["Onerahi"]
    booked = sample("--find", "appointments")["results"]
    assert [r["clinic"] for r in booked] == ["Kaikohe", "Whangārei"]
    for query in ("", " ", "No such place"):
        assert sample("--find", query)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"], capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    assert "180 days" in sample(page=PAGE.replace("2026", "2024"))["meta"]["warning"]
    for bad in ("blocked", "", PAGE[:-10], PAGE.replace("2026", "2027"),
                PAGE.replace("2026-12-18", "2026-12-17"), PAGE.replace("does not", "does"),
                PAGE.replace("Ear clinic schedules", "Elsewhere"), PAGE + '<a rel="next">'):
        assert sample(page=bad)["error"]["code"] == 6
    styled = PAGE.replace('<h3 class="text-break">Whangārei', '<h3 class="text-break mb-2">Whangārei')
    found = sample("--find", "Onerahi", page=styled)
    assert found["results"][0]["area"] == "Whangārei area"
    cancelled = PAGE.replace("<h4>Dates</h4>", "<p>All visits cancelled until further notice.</p><h4>Dates</h4>", 1)
    below = PAGE.replace('<div class="row"></div>',
                         '<div class="row"><div class="col-12 col-lg-12 ">'
                         '<p>All visits cancelled until further notice.</p></div></div>', 1)
    for bad in (cancelled, below, PAGE.replace("Location", "Other", 1),
                PAGE.replace("9am to 2:15pm", "99am to 2:15pm"), PAGE.replace("Monday 11", "Monday 32"),
                PAGE.replace("(9am to", "(99am to"), PAGE.replace("Tuesday 2 February", "Tuesday 30 February"),
                PAGE.replace('class="accordion-body"', 'class="other"', 1),
                PAGE.replace("booked appointments only", "new", 1),
                PAGE.replace("9am to 2:15pm", ""), PAGE.replace('id="sample"', 'id="sample" hidden'),
                PAGE.replace("Monday 11", "<del>Monday 11</del>"), PAGE.replace("Monday 11", "unknown"),
                PAGE.replace("Example clinic", "<span hidden>Example clinic</span>")):
        m = sample(page=bad)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 2
        assert "Kaikohe" in m["skipped"][0] and sample("--find", "Kaikohe", page=bad)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        failure = sample(page=exc)
        assert not failure["results"] and failure["error"]["code"] == code
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "30"


def check_empty():
    import re
    empty = re.sub(r'<div class="accordion-item".*?<div class="row"></div></div></div>', "", PAGE, flags=re.S)
    assert sample(redirect="/")["results"]
    assert sample(redirect="/archive")["error"]["code"] == 6
    assert sample(page=empty)["error"]["code"] == 6
    one = empty.split("Whangārei area")[0] + "Whangārei area" + PAGE.split("Whangārei area")[1]
    partial = sample("--find", "Whangarei", page=one)
    assert partial["meta"]["partial"] and len(partial["results"]) == 2
    assert partial["meta"]["total"] == 2 and partial["meta"]["skipped_count"] == 0
    assert "Mid North" in partial["meta"]["notes"][-1]
    assert sample("--find", "Kaikohe", page=one)["error"]["code"] == 6
    assert sample(page=PAGE.replace("accordion-item", "other"))["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    tests()
    raise SystemExit(run_contract_test(ROOT))
