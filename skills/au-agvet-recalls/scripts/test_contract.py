#!/usr/bin/env python3
"""Offline recall index and CLI tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=cli.SOURCE_URL):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    out = io.StringIO()
    with patch.object(cli, "local_date", return_value=TODAY), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_cli():
    page = SAMPLE.read_text()
    with patch.object(cli, "local_date", return_value=TODAY.replace(year=2027)), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.SOURCE_URL)):
        assert "90 days" in cli.lookup()["meta"]["notice"]
    data = invoke(page, 0, "--product", "hÓlDeR")
    assert data["meta"]["returned"] == 1 and data["meta"]["total"] == 3 and data["meta"]["paging_complete"]
    result = invoke(page, 0, "--number", "01234")
    assert len(result["results"]) == 2 and result["meta"]["index_unknown_dates"] == 1
    assert result["results"][1]["date_as_printed"] == "11 November 206"
    for old, new in (("<tbody>\n<tr>", '<tbody>\n<tr style="display:none">'),
                     ("<tbody>\n<tr>", "<tbody>\n<tr hidden>"),
                     ("<span>000010,", '<span style="text-decoration:line-through">000010,'),
                     ("<span>000010,", '<span class="hidden">000010,'),
                     ("<a href=", '<a aria-hidden="true" href=')):
        changed = invoke(page.replace(old, new, 1), 0)
        assert changed["meta"]["partial"] and changed["meta"]["skipped_count"] == 1, new
        assert changed["meta"]["skipped"][0]["position"] == 1
        assert changed["meta"]["returned"] == 2 and "000010" not in str(changed)
    for damaged in ("�", "&#xfffd;", "&#65533;"):
        altered = page.replace("000010", "00" + damaged + "010")
        partial = invoke(altered, 0)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"][0]["product"] == "Example 1 mg/ml"
        assert partial["meta"]["returned"] == 2 and "�" not in str(partial["results"])
        assert invoke(altered, 0, "--product", "holder")["results"] == data["results"]
        invoke(page.replace("Batch number(s)", "Batch" + damaged), 6)
        invoke(page.replace("17 December", "1" + damaged + " December"), 6)
    for tag in ("table", "tbody", "thead", "th"):
        invoke(page.replace(f"<{tag}>", f'<{tag} style="display:none">', 1), 6)
    origin = "https://www.apvma.gov.au"
    absolute = page.replace('href="/', f'href="{origin}/')
    assert invoke(absolute, 0)["results"] == invoke(page, 0)["results"]
    appendix = '<a href="/node/12345#Appendix">Appendix</a>'
    mixed = absolute.replace("All batches", appendix)
    assert invoke(mixed, 0)["results"][1]["batch_text"] == "Appendix"
    assert invoke(mixed, 0)["results"][1]["appendix_url"] == origin + "/node/12345#Appendix"
    marked = page.replace("Example 1", "Example® 1").replace("Example*", "Example* Spray")
    marked = marked.replace("Sample holder", "Sample Genusspp.")
    for query, printed in [("Example 1", "Example® 1 mg/ml"), ("Exāmple–Spray", "Example* Spray"),
                           ("*", "Example* Spray"), ("Genus spp", "Sample Genusspp.")]:
        match, = invoke(marked, 0, "--product", query)["results"]
        assert match["product"] == printed and match["appendix_url"] is None
    broken = invoke(page.replace("000010", "A & B"), 0)
    assert broken["meta"]["returned"] == 2 and broken["meta"]["skipped_count"] == 1
    assert broken["meta"]["skipped"][0]["product"] == "Example 1 mg/ml"
    hidden = invoke(page.replace("<td><a", "<td hidden><a", 1), 0)
    assert hidden["meta"]["skipped"][0]["product"] is None
    absent = invoke(page.replace('<td><a href="/node/12345">Example*</a></td>', ''), 0)
    assert absent["meta"]["skipped"][0]["product"] is None
    spaced = page.replace("Sample holder", "Sample Genus spp.")
    assert invoke(spaced, 0, "--product", "Gēnusspp")["results"][0]["product"] == "Sample Genus spp."
    missing = invoke(page.replace("000010", "A & B"), 6, "--product", "Example 1")
    assert missing["meta"]["skipped"] == broken["meta"]["skipped"]
    invoke(page.replace("</tr>", "", 2), 6)
    for other in ("https://www.apvma.gov.au.invalid", "http://www.apvma.gov.au", "//www.apvma.gov.au",
                  "https://www.apvma.gov.au@invalid.test"):
        partial = invoke(absolute.replace(origin + "/node/", other + "/node/"), 0)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"][0]["product"] == "Example*"
        assert partial["meta"]["returned"] == 2 and partial["meta"]["total"] == 3
        assert all(r["notice_url"].startswith(origin + "/") for r in partial["results"])
        invoke(absolute.replace(origin, other), 6)
    duplicate = invoke(page.replace("/node/12345", cli.PATH + "/example-notice"), 0)
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["meta"]["returned"] == 1
    invoke(page.replace("All batches", ""), 6, "--product", "Example*")
    for partial_page in (page.replace("All batches", ""), page.replace("12 December", "21 December"),
                         page.replace("11 November 206", "11 November 205"),
                         page.replace("/node/", "https://example.com/"),
                         mixed.replace("#Appendix", "#Other")):
        partial = invoke(partial_page, 0)
        assert partial["meta"]["partial"] and partial["meta"]["returned"] == 2
    for args in (("--number", "1234"), ("--number", "N/A"), ("--product", "  "),
                 ("--product", "absent"), ("--page", "2")):
        invoke(page, 2, *args)
    for bad in ("", page[:-12], page.replace("Batch number(s)", "Batch"),
                page.replace("2025</h3>", "2024</h3>"),
                page.replace("Past recalls", "Archive"), page + '<a rel="next">Next</a>'):
        invoke(bad, 6)
    invoke("<meta content='bm-verify='>", 4)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


def check_empty_listing():
    import re
    sample = SAMPLE.read_text()
    for count in (1, 0):
        empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", sample, count=count, flags=re.S)
        doc = invoke(empty, 0)
        assert len(doc["results"]) == count and "2026" in doc["meta"]["notice"]
        assert "Recall status unknown" in doc["meta"]["notice"]
        invoke(empty.replace("<html>", "<html><p>Service unavailable</p>"), 6)
        invoke(empty.replace("<tbody>", "Service unavailable<tbody>", 1), 6)
        invoke(empty.replace("</tbody>", "unavailable</tbody>"), 6)
    invoke(sample.replace("<tr", "<other"), 6)
    invoke(sample, 6, final=cli.ORIGIN + "/")


if __name__ == "__main__":
    check_empty_listing()
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
