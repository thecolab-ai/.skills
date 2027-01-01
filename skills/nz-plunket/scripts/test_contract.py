#!/usr/bin/env python3
"""Check local filters, source mapping, paging and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture

REGIONS = [dict(option="Example / West", value="example-west")]
ARGS = ["--region", "Example West"]


def invoke(code, args=ARGS, body=SAMPLE, regions=REGIONS, final=None, directory=cli.BASE + "locationFilters/",
           detail=None, detail_url=cli.BASE + "example/"):
    def reply(value, url):
        if isinstance(value, Exception):
            return value
        raw = value if isinstance(value, str) else json.dumps(value)
        return raw.encode(), "application/json", url

    out = io.StringIO()
    replies = [reply(regions, directory), reply(body, final or cli.BASE + "search/?region=example-west&page=1")]
    if detail is not None:
        replies.append(reply(detail, detail_url))
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(0, [])["results"] == [{"region": "Example / West", "value": "example-west"}]
    data = invoke(0, ARGS + ["--keyword", "GrOup"])
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["meta"]["source_url"].endswith("?region=example-west&page=1")
    assert invoke(0, ARGS + ["--keyword", "squāre"])["meta"]["returned"] == 2
    mixed = json.loads(SAMPLE)
    clinic = mixed["data"][0]["results"].pop(0)
    clinic["group"] = None
    mixed["data"].append({"title": "", "results": [clinic]})
    grouped, ungrouped = invoke(0, body=mixed)["results"]
    assert grouped["area"] == "Sample Area" and ungrouped["area"] is None
    mixed["data"][1]["title"] = "Sample Area"
    assert invoke(0, body=mixed)["results"] == [grouped]
    for args in (["--region", "unknown"], ARGS + ["--keyword", "none"], ["--keyword", "x"], ["--page", "2"]):
        invoke(2, args)
    for old, new in (('"total": 2', '"total": 3'), ('null', '10'),
                     ("Example West", "Other"), ("Sample Area", "Different")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    for old, new, name in (("hours", "other", "Example Clinic"), ("group/", "", "Example Group"),
                           ("www.plunket", "other", "Example Clinic")):
        partial = invoke(0, body=SAMPLE.replace(old, new, 1))
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and name in meta["skipped"][0]
        assert meta["total"] == 2 and meta["returned"] == 1 and partial["results"][0]["name"] != name
    broken = SAMPLE.replace("hours", "other", 1)
    assert "Cannot rule out" in invoke(6, ARGS + ["--keyword", "Clinic"], body=broken)["error"]["message"]
    invoke(6, body=SAMPLE.replace("hours", "other"))
    assert invoke(0, [], regions=[None, *REGIONS])["meta"]["skipped"] == ["region 1"]
    duplicate = [dict(option="Other", value="other"), *REGIONS, *REGIONS]
    data = invoke(0, [], regions=duplicate)
    assert data["meta"]["skipped_count"] == 2 and data["results"] == [{"region": "Other", "value": "other"}]
    invoke(6, regions=duplicate)
    for broken in ({"option": "Exāmple West"}, {"value": "example-west"}):
        invoke(6, regions=[*REGIONS, broken])
    invoke(6, regions=[None])
    invoke(6, ["--region", "unknown"], regions=[None, *REGIONS])
    invoke(6, body=dict(json.loads(SAMPLE), error="maintenance"))
    invoke(6, regions=[])
    invoke(6, regions=REGIONS * 2)
    invoke(4, regions=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


def check_details():
    page = """<html><h1>Example Clinic</h1><article class="card" aria-label="Example Clinic">
    <div><h4>Access details</h4><span>Ramp;&nbsp;</span><span>Stairs</span></div>
    <div><h4>Parking details</h4>Street</div><div><h4>Bathroom details</h4>Accessible</div></article>
    <div class="mt--12 cms-content"><p><strong>Christmas and New Year</strong></p>
    <p>Rooms reopen Monday.</p><p>Group resumes Tuesday.</p><h3>Other</h3></div></html>"""
    body = json.loads(SAMPLE)
    body["data"][0]["results"][0]["phone"] = "Example phone option 2"
    clinic, group = invoke(0, body=body)["results"]
    assert clinic["phone"] == "Example phone option 2" and group["phone"] is None
    for bad in (123456, ["phone"], "�"):
        body["data"][0]["results"][0]["phone"] = bad
        data = invoke(0, ARGS + ["--keyword", "Clinic"], body=body)
        assert data["results"] == [dict(clinic, phone=None)]
        assert data["meta"]["partial"] and "phone" in data["meta"]["notice"]
        assert not data["meta"]["skipped_count"]
        invoke(2, ARGS + ["--keyword", "missing"], body=body)
    args = ARGS + ["--keyword", "“Example–Clīnic”", "--details"]
    row, = invoke(0, args, detail=page)["results"]
    assert (row["parking"], row["access"], row["bathroom"]) == ("Street", "Ramp; Stairs", "Accessible")
    assert row["holiday_notice"].endswith("Rooms reopen Monday. Group resumes Tuesday.")
    assert invoke(0, args, detail=page.replace("Christmas", "Other"))["results"][0]["holiday_notice"] is None
    invoke(2, ["--details"])
    invoke(2, ARGS + ["--details"])
    assert invoke(6, args, detail=page, detail_url=cli.BASE)["meta"]["source_url"] == cli.BASE + "example/"
    for bad in (page[:-10], page.replace("Example", "Another", 1), page.replace("card", "new"), "outage"):
        invoke(6, args, detail=bad)
    invoke(5, args, detail=cli.nzfetch.FetchError("timeout"))


def check_paging():
    for extra in (dict(nextPage=2), dict(page=2), dict(totalPages=2), dict(next_page_url="?page=2")):
        invoke(6, body=dict(json.loads(SAMPLE), **extra))


def check_empty_listing():
    region = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    slug = "zznonexistentregion"
    args = ["--region", slug]
    regions = [dict(option=region["searchLocationNice"], value=slug)]
    search = cli.BASE + "search/"
    final = search + "?region=" + slug + "&page=1"
    result = invoke(0, args, region, regions, final)
    assert result["results"] == [] and "No services listed" in result["meta"]["notice"]
    invoke(0, args, region, regions, search + "?page=1&region=" + slug)
    for url in (search, search + "?page=1", final[:-1] + "2", final + "&region=other",
                final.replace(slug, "other"), final.replace("search/", "other/")):
        invoke(6, args, region, regions, url)
    for changes in (dict(total=1), dict(data={}), dict(next=2), dict(error="maintenance"),
                    dict(data=[{"title": "", "results": []}]), dict(searchLocationNice="Other")):
        invoke(6, args, dict(region, **changes), regions, final)
    invoke(6, directory=cli.BASE)
    invoke(6, body="")


if __name__ == "__main__":
    check_paging()
    check_details()
    check_empty_listing()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
