#!/usr/bin/env python3
"""Offline TEQSA panel and network checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, SLUG, URL, fixtures


def invoke(code, page=SAMPLE, slug=SLUG):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch", side_effect=[page]) as fetch:
        assert cli.main([slug, "--json"]) == code, out.getvalue()
        assert fetch.call_count == int(code != 2)
    data = json.loads(out.getvalue())
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (SAMPLE.encode(), "text/html", URL + "/")
        assert cli.lookup([SLUG])["results"]
        fetch.return_value = (SAMPLE.encode(), "text/html", cli.ROOT + "/national-register")
        assert cli.lookup([SLUG])["error"]["code"] == 6
    data = invoke(0)
    assert data["meta"]["source_url"] == URL and data["meta"]["total"] == 1
    assert "latest_data" not in data["meta"] and data["meta"]["retrieved_at"].endswith("Z")
    relative = SAMPLE.replace(URL, "/provider/" + SLUG)
    assert invoke(0, relative)["results"] == data["results"]
    invoke(6, relative + "<link href='/provider/another' rel='canonical'>")
    invoke(6, relative.replace(SLUG, "other"))
    invoke(6, SAMPLE.replace(URL, "//other.example/provider/" + SLUG))
    for link in (URL, URL + "/"):
        assert invoke(0, slug=link)["meta"]["source_url"] == URL
    row, = data["results"]
    assert row["head_office_address"] == "750 Collins Street, DOCKLANDS VIC 3008"
    contact = SAMPLE.replace("www.monashcollege.edu.au", "college.example")
    assert invoke(0, contact)["results"][0]["website"] == "https://college.example"
    absent = SAMPLE.replace("Head Office Address", "Other").replace(">Website<", ">Other<")
    row, = invoke(0, absent)["results"]
    assert row["head_office_address"] is None and row["website"] is None
    unsafe = contact.replace("https://college.example", "javascript:void(0)")
    assert invoke(0, unsafe)["results"][0]["website"] is None
    for bad_link in ("https://...", "https://college.example/&#xfffd;", "https://college.example/a&#10;b"):
        assert invoke(0, contact.replace("https://college.example", bad_link))["results"][0]["website"] is None
    # Optional contact problems must not discard the registration record.
    address = data["results"][0]["head_office_address"]
    for bad_address in (" ", "Room \ufffd", "<span>Unverified</span>"):
        record, = invoke(0, SAMPLE.replace(address, bad_address))["results"]
        assert record == dict(data["results"][0], head_office_address=None)
    assert invoke(0, SAMPLE.replace(address, "Te Whare Wānanga<br />Level 2"))["results"][0][
        "head_office_address"] == "Te Whare Wānanga Level 2"
    assert invoke(0, SAMPLE.replace("CRICOS Registration Code", "Other"))["results"][0]["cricos_code"] is None
    for slug in ("../other", "", "Monash College", "monash?test", URL + "?test",
                 URL + "/other", URL.replace("www.", "other."), URL.replace("provider", "search")):
        invoke(2, slug=slug)
    for bad in ("", SAMPLE[:-100], SAMPLE + SAMPLE, SAMPLE.replace(SLUG, "other"),
                SAMPLE.replace("Status", "Type"), SAMPLE.replace("PRV12139", "unknown"),
                SAMPLE.replace("19/07/2029", "<div>"),
                SAMPLE.replace("19/07/2029", "19/07/20\ufffd9")):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("blocked"))
    invoke(5, cli.nzfetch.FetchError("404"))
    invoke(5, cli.nzfetch.FetchError("upstream unavailable"))
    assert invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["provider_url", "registration_panels", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
