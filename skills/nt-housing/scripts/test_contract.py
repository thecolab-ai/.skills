#!/usr/bin/env python3
"""Offline checks for regional selection, prose changes and missing data."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0, final=cli.SOURCE):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke("--region", "alice springs")
    assert invoke("--region", "Álice–Springs")["results"] == data["results"]
    assert data["meta"]["matched_regions"] == 1 and data["meta"]["total_regions"] == 4
    assert data["results"][0]["house_rent_aud"] == 420 and data["meta"]["currency"] == "AUD"
    assert data["meta"]["page_updated"] == "2026-07-10" and data["meta"]["paging_complete"]
    assert cli.parse(PAGE, date(2030, 1, 1))[1][0]["quarter_end"] == "2026-06-30"
    assert "Current values unknown" in data["meta"]["note"]
    darwin = invoke("--region", "Dārwin")
    assert darwin["results"][0]["region"] == "Greater Darwin" and "Palmerston" in darwin["meta"]["note"]
    assert darwin["results"][0]["house_sales"] == 33 and darwin["results"][0]["unit_sales"] is None
    counts = PAGE.replace("was 8.", "was 8, with no unit sales recorded.").replace(
        "$321,000.", "$321,000.</p></li><li><p>the number of houses and units sold was 32 and 4, respectively.")
    counts = counts.replace(
        "33 over the year.", "33 over the year.</p></li><li><p>number of units sold increased by 1.2% to 1,021 over the year.")
    rows = invoke(page=counts)["results"]
    assert [(r["house_sales"], r["unit_sales"]) for r in rows] == [(33, 1021), (None, None), (32, 4), (8, 0)]
    assert rows[-1]["unit_sale_aud"] is None and invoke()["results"][-1]["unit_sales"] is None
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(counts.encode(), "text/html", cli.SOURCE)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--region", "Tennant Creek"]) == 0 and "unit · sales 0" in out.getvalue()
    commented = PAGE.replace("was 8.", "was 8.<!-- $900 -->")
    assert invoke(page=commented)["results"][-1]["house_sales"] == 8
    invoke("--region", "Unknown", code=2)
    invoke(final=cli.SOURCE + "?archived=1", code=6)
    invoke(page=PAGE.replace("</html>", '<a rel="next">More</a></html>'), code=6)
    for bad, region in [(PAGE.replace("$310", "$310.50"), "Katherine"),
                        (counts.replace("was 8,", "was 0,"), "Tennant Creek"),
                        (counts.replace("1,021 over", "0 over"), "Greater Darwin"),
                        (counts.replace("32 and 4,", "32 and <del>4</del>,"), "Katherine"),
                        (PAGE.replace("$410", "$410 per month"), "Katherine"),
                        (PAGE.replace("$400 000", "$500 000"), "Greater Darwin"),
                        (PAGE.replace("</li>", "", 1), "Greater Darwin"),
                        (PAGE.replace("$420", "unknown"), "Alice Springs"),
                        (counts.replace("32 and 4, respectively", "32"), "Katherine"),
                        (PAGE.replace("was 8.", "was 8.</p></li><li><p>the number of houses sold was 6."), "Tennant Creek")]:
        partial = invoke(page=bad)
        assert partial["meta"]["skipped_count"] == 1 and region in partial["meta"]["skipped"][0]
        assert len(partial["results"]) == 3 and all(r["region"] != region for r in partial["results"])
        assert invoke("--region", region, page=bad, code=6)["meta"]["partial"]
    for page in ("", PAGE[:-20], PAGE.replace("June", "March", 1), PAGE.replace("Key facts", "Under maintenance"),
                 PAGE.replace("July 2026", "July 2099"), PAGE.replace("July 2026", "May 2026"),
                 PAGE.replace("Katherine", "Elsewhere"), PAGE.replace("house rents", "rents"),
                 PAGE.replace("units sold", "houses sold"), PAGE.replace("median price", "unclear price")):
        invoke(page=page, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
