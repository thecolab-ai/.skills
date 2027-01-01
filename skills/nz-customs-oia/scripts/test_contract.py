#!/usr/bin/env python3
"""Exercise the Customs index using a trimmed public response."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FOLDER = SKILL / "tests/fixtures"
PAGE = (FOLDER / "listing.html").read_text(encoding="utf-8")
DATA = (FOLDER / "source-sample.json").read_text(encoding="utf-8")


def check(*args, code=0, page=PAGE, data=DATA):
    output = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[page, data]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    out = check("general", "--limit", "1")
    meta = out["meta"]
    assert meta["truncated"] and meta["matched"] == meta["total"] == 2 and meta["returned"] == 1
    assert meta["paging_complete"] and meta["latest_data"] == "2026-12-10" and "%2C" in meta["api_url"]
    row, = out["results"]
    assert row["published"] == meta["latest_data"] and row["size"] == "875 KB"
    assert row["url"] == "https://www.customs.govt.nz/media/xvfchvmn/1080-imports-from-january-2023-to-june-2026.pdf"
    found = check("general", "--topic", "an IMPORTER")
    assert found["results"][0]["title"] == "Customs selection of consignments for inspection"
    assert found["meta"]["matched"] == 1 and not found["meta"]["truncated"]


def hostile():
    check("unknown", code=2)
    for args in (["--topic", " "], ["--topic", "missing"], ["--limit", "501"]):
        check("general", *args, code=2)
    for page in ("", PAGE.replace("General", "Media"), PAGE.replace("data-category", "category")):
        check("general", code=6, page=page)
    for data in ("", DATA[:-5], DATA.replace("publishDate", "date"), DATA.replace("2026", "2999"),
                 DATA.replace("/media/", "//third-party/"), DATA.replace('"pageNumber": 1', '"pageNumber": 2'),
                 DATA.replace('"totalResults": 2', '"totalResults": 3')):
        check("general", code=6, data=data)
    check("general", code=6, data=json.dumps(dict(json.loads(DATA), errors=["unavailable"])))
    check("general", code=6, page="<!--" + PAGE + "-->")
    template = json.loads(DATA)
    template["results"][1] = template["results"][0]
    duplicate = check("general", data=json.dumps(template))
    assert duplicate["meta"]["skipped"] == [{"position": 2, "name": template["results"][0]["title"]}]
    assert len(duplicate["results"]) == 1
    template.update(totalResults=1, results=[])
    check("general", code=6, data=json.dumps(template))
    check("general", code=4, page=cli.nzfetch.Blocked("403"))
    check("general", code=5, data=cli.nzfetch.FetchError("timeout"))
    err = check("general", code=4, data=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert err["error"]["retry_after"] == "60"


def check_empty():
    empty = (FOLDER / "empty.json").read_text()
    check("general", code=6, data=json.dumps(dict(json.loads(empty), errors=["unavailable"])))
    check("general", code=6, data=json.dumps(dict(json.loads(empty), nextPage=2)))
    check("general", code=6, page=PAGE.split("data-page-size")[0], data=empty)
    args = ["general"]
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "fetch", side_effect=[PAGE, empty]), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no documents listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]


def check_redirects():
    url = cli.INDEX + "/general-oias"
    api, query = cli.listing_url(PAGE, "general").split("?")
    empty = (FOLDER / "empty.json").read_bytes()
    reordered = "&".join(reversed(query.split("&")))
    for final, code in ((api + "?" + reordered, 0), (api, 6), (api + "?" + reordered.split("&category")[0], 6)):
        replies = [(PAGE.encode(), "text/html", url + "/"), (empty, "application/json", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.run(["general"]).get("error", {}).get("code", 0) == code


def check_documents():
    found = check("general", "--topic", "OIA 26–383")
    row, = found["results"]
    assert row["title"] == "Customs selection of consignments for inspection"
    assert row["filename"] == "oia-26-383-response-proactive-release.pdf"
    assert found["meta"]["matched"] == 1 and not found["meta"]["partial"]
    # A filename-only hit can push a later summary past the limit.
    mixed = DATA.replace("1080-imports-", "importer-1080-imports-")
    args = ("general", "--topic", "importer", "--limit", "1")
    both = check(*args, data=mixed)
    assert both["meta"]["matched"] == 2 and both["meta"]["truncated"]
    original = check(*args, "--no-filename", data=mixed)
    assert original["results"] == [row]
    assert original["meta"]["matched"] == 1 and not original["meta"]["truncated"]
    miss = check("general", "--topic", "26-383", "--no-filename", code=2)
    assert "filename" not in miss["error"]["message"]
    check("general", "--topic", "r2gb0xm1", code=2)
    template = json.loads(DATA)
    first, second = template["results"]
    for bad in (None, dict(first, publishDate="wrong"), dict(first, docType="exe"),
                dict(first, description=1), dict(first, url="//another.example/file.pdf"),
                dict(first, title=None), dict(first, publishDate="10 Dec 2999")):
        data = json.dumps(dict(template, results=[bad, second]))
        result = check("general", data=data)
        assert result["results"] == [row]
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
        assert meta["matched"] == meta["returned"] == 1
        assert meta["skipped"][0]["position"] == 1
        if bad and bad.get("title"):
            assert meta["skipped"][0]["name"] == first["title"]
        assert check("general", "--topic", "1080", code=6, data=data)["meta"]["skipped_count"] == 1
    data = json.dumps(dict(template, results=[dict(first, title=""), second]))
    assert check("general", data=data)["meta"]["skipped"][0]["name"] == first["url"].split("/")[-1]
    output = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[PAGE, data]), redirect_stdout(output):
        assert cli.main(["general"]) == 0
    assert "Skipped 1" in output.getvalue() and "1080-imports" in output.getvalue()


if __name__ == "__main__":
    check_documents()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
