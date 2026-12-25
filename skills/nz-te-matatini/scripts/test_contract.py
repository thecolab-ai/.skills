#!/usr/bin/env python3
"""Check Te Matatini festival pages and shared placings."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["head"] + F["overall"] + F["awards"]


def invoke(code, response, *args, year="2007", index=F["index"]):
    def fetch(url, **kw):
        if isinstance(response, Exception):
            raise response
        text = index if url == cli.URL else response
        return text.encode(), "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(io.StringIO()) as out:
        result = cli.main([year, *args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--category", "poi")
    assert data["meta"]["total"] == 5 and data["meta"]["latest_data"] == "2007"
    assert "Historical" in data["meta"]["warning"] and data["meta"]["paging_complete"]
    row, = data["results"]
    assert row["category"] == "POI" and row["lines"][0].startswith("(first equal) Tauira-mai-Tawhiti")
    assert row["lines"][0].endswith("Te Rerenga Kotuku")
    assert invoke(0, PAGE, "--category", "Mōte’atea")["results"][0]["category"] == "MOTEATEA"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    overall, = cli.paragraphs(F["tied"])
    assert overall[1:] == ["Second Equal:", "Whāngārā mai Tawhiti", "Te Kapa Haka o Ngāti Whakaue"]
    invoke(2, PAGE, "--category", "unknown")
    invoke(2, PAGE, "--category", " ")
    invoke(2, PAGE, year="2021")
    invoke(2, PAGE, year="abcd")
    invoke(2, PAGE, "--page", "2")
    invoke(6, PAGE, index=F["index"].replace("2000-2009", "2010-2019"))
    for bad in ("", PAGE[:-8], PAGE.replace("2007", "2005"), PAGE.replace("HAKA :", "POI :"),
                PAGE.replace("QUALIFYING", "NEXT"), PAGE.replace(F["overall"], ""),
                PAGE.replace("WHAKAEKE", "WHAKAA"), PAGE + '<a rel="next">',
                PAGE + '<a href="/two"><span>Next</span></a>'):
        invoke(6, bad)
    # Decade tiles on the archive are not paging. A real next page is.
    invoke(0, PAGE, index=F["index"].replace("</html>", f'<a href="{cli.PATH}2000-2009/">See more</a></html>'))
    invoke(6, PAGE, index=F["index"].replace("</html>", '<a href="?p=2">Next page</a></html>'))
    invoke(6, PAGE, index=F["index"].replace("</html>", f'<a href="{cli.PATH}?p=2">Next page</a></html>'))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
