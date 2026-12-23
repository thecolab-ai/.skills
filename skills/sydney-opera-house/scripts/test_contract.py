#!/usr/bin/env python3
"""Offline date, listing and pagination checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill

DAY = "2027-01-02"


def invoke(day=DAY, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli, "datetime") as clock, patch.object(
            cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure):
        clock.now.return_value.date.return_value = cli.date(2026, 12, 31)
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["--date", day, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    assert invoke()["meta"]["total_matches"] == 1
    invoke("2027-02-29", expected=2)
    invoke("2026-01-01", expected=2)
    invoke("2027-01-03", expected=6)
    empty = SAMPLE.split('<div class="view-content">')[0] + '<div class="view-empty"></div></main></html>'
    invoke(feed=empty, expected=2)
    for old in ("card__dates", "card__venue", "card__link", "</html>", "views-view-responsive-grid__item"):
        invoke(feed=SAMPLE.replace(old, "missing"), expected=6)
    query = "?" + urlencode(cli.params(DAY, 0)) + "&amp;page="
    first = f'<ul class="pager__items"><a href="{query}0" aria-current="page"></a>'
    first += f'<li class="pager__item--next"><a href="{query}1" rel="next"></a></li></ul>'
    last = f'<ul class="pager__items"><a href="{query}1" aria-current="page"></a></ul>'
    page1 = SAMPLE.replace("</main>", first + "</main>")
    page2 = SAMPLE.replace("</main>", last + "</main>").replace("la-boheme", "another")
    result = invoke(failure=[page1, page2])
    assert len(result["results"]) == 2 and len(result["meta"]["page_urls"]) == 2
    invoke(expected=6, failure=[page1, page1])
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
