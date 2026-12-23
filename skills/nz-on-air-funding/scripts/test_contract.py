#!/usr/bin/env python3
"""Offline checks with a trimmed decision from © NZ On Air."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/tvnz.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_text") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response
        exit_code = cli.main(["search", "TVNZ", "--json", *args])
    data = json.loads(out.getvalue())
    assert code == exit_code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == "NZ On Air"
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0, SAMPLE)
    row, = data["results"]
    assert row["month"] == "2010-08" and row["amount_nzd"] == 408947
    assert row["production_company"] == "Television New Zealand"
    assert row["subtype"] == "TV Captioning & Audio Description" and row["platform"] is None
    assert data["meta"]["complete"] and data["meta"]["total"] == 1


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    platform = SAMPLE.replace("<dt>Date:", "<dt>Primary Platform:</dt><dd>TVNZ 2</dd></div><div><dt>Date:")
    assert invoke(0, platform)["results"][0]["platform"] == "TVNZ 2"
    assert invoke(0, SAMPLE.replace("2010", "2099"))["results"][0]["future_dated"]
    two = SAMPLE.replace(">1</strong> decision", ">21</strong> decisions").replace(
        "</main>", '<p class="pagination__info">Page <strong>2</strong> of <strong>2</strong></p></main>')
    meta = invoke(0, two, "--page", "2")["meta"]
    assert not meta["complete"] and meta["next_page"] is None and meta["source_url"].endswith("&p=2")
    invoke(6, two)
    invoke(2, SAMPLE, "--page", "0")
    invoke(2, cli.nzfetch.FetchError("HTTP 404"), "--page", "3")
    invoke(2, SAMPLE, "--bogus")
    invoke(2, '<input name="q" value="TVNZ"><div class="search-page__results-wrapper">No results found for</main>')
    for old, new in (("TVNZ", "other"), ("$408,947", "$408,94"), ("Date:", "Year:"),
                     ("Aug 2010", "Aug"), ("</details>", ""), ("</main>", ""), ("Funding type", "Type")):
        invoke(6, SAMPLE.replace(old, new))
    invoke(4, cli.nzfetch.Blocked("blocked"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print("[PASS] decisions, amounts, dates, pagination, missing fields and outages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
