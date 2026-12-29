#!/usr/bin/env python3
"""Verify the latest filing, filters, price reconciliation and failure modes."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, CSV_URL, check_fixture


def cases():
    doc = check_fixture()
    hobart = (doc["page"].replace("Sydney", "Hobart").replace("NSW", "TAS").replace("-nsw.csv", "-tas.csv")
              .replace("<td>$3.78</td>", "<td>no ALDI</td>")
              .replace("postcode 2204 (Arncliffe)</td> </tr>", "ALDI doesn't trade</td> </tr>"))
    assert set(cli.resolve(hobart, "Hobart", date(2026, 12, 23))[3]) == {"Woolworths", "Coles"}
    with patch.object(cli, "local_day", return_value=date(2026, 12, 23)), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[
                (doc["page"].encode(), "text/html", cli.ROOT + "/archive/"),
                (doc["csv"].encode(), "text/csv", CSV_URL)]) as get:
        assert cli.request(ARGS).get("error", {}).get("code") == 6
        assert get.call_count == 1
    with patch.object(cli, "local_day", return_value=date(2026, 12, 23)) as day, \
            patch.object(cli, "listing", return_value=doc["page"]) as page, \
            patch.object(cli.nzfetch, "fetch_bytes") as raw:
        for args in (["Canberra"], ["Sydney", " "]):
            assert cli.request(args)["error"]["code"] == 2
        page.assert_not_called()
        raw.return_value = (doc["csv"].encode(), "text/csv", CSV_URL)
        assert cli.request(["Sydney", "missing"])["error"]["code"] == 2
        raw.return_value = doc["csv"].encode(), "text/csv", CSV_URL + "#basket"
        assert cli.request(ARGS)["results"]
        for body, url in ((b"", CSV_URL), (doc["csv"].encode(), CSV_URL.replace("nsw", "vic"))):
            raw.return_value = body, "text/csv", url
            assert cli.request(ARGS)["error"]["code"] == 6
        raw.return_value = (doc["csv"].encode(), "text/csv", CSV_URL)
        for term, field in (("bananas–Cāvendish", "item"), ("Coles Bananas", "product"),
                            ("bananas 6", "item and specification")):
            data = cli.request(["Sýdney", term])
            assert len(data["results"]) == 3 and data["meta"]["matched_by"] == field
        for old, new in (("Woolworths,", "Unknown,"), ("no,no", "no,?"), ("2026-12-02", "2026-11-25"), ("4.32", "?"),
                         ("133211", ""), ("133211", "\ufffd"), ("133211", "1,2")):
            raw.return_value = (doc["csv"].replace(old, new, 1).encode(), "text/csv", CSV_URL)
            data = cli.request(ARGS)
            m = data["meta"]
            store = "Unknown" if new == "Unknown," else "Woolworths"
            assert m["partial"] and m["skipped_count"] == 1 and store+" Cavendish bananas" in m["skipped"][0]
            assert m["total"] == 3 and [r["store"] for r in data["results"]] == ["Coles", "ALDI"]
            assert m["full_basket_totals"]["Woolworths"] == "4.32"
            assert cli.request(["Sydney", "missing"])["error"]["code"] == 6
        extra = '2026-12,,Sydney,TOTAL,"Split by Store — example",,Split,,,,,,112.66\n'
        for price in ("112.66", "115.00"):
            body = doc["csv"] + extra.replace("112.66", price)
            raw.return_value = (body.encode(), "text/csv", CSV_URL)
            data = cli.request(ARGS)
            assert len(data["results"]) == 3
            if price == "112.66":
                assert data["meta"]["split_by_store_total"] == price
            else:
                assert data["meta"]["split_by_store_total"] is None and data["meta"]["skipped_count"] == 1
        body = doc["csv"].replace(doc["csv"].splitlines()[1], "broken")
        raw.return_value = (body.encode(), "text/csv", CSV_URL)
        assert cli.request(ARGS)["meta"]["skipped_count"] == 1
        raw.return_value = (doc["csv"].encode(), "text/csv", CSV_URL)
        page.return_value = "<!--" + doc["page"] + "--></html>"
        assert cli.request(ARGS)["error"]["code"] == 6
        page.return_value = doc["page"]
        for old, new in (("4.32", "4.31"), ("ALDI", "Coles"), ("priced_on", "listed"),
                         ("Sydney", "Perth"),
                         ("\n\n", "\n"), ("3.78\n", "3.7")):
            raw.return_value = (doc["csv"].replace(old, new, 1).encode(), "text/csv", CSV_URL)
            data = cli.request(ARGS)
            assert data["error"]["code"] == 6 and not data["results"], old
        raw.return_value = (doc["csv"].encode(), "text/csv", CSV_URL)
        for broken in (doc["csv"].replace("Cavendish bananas", "Cavendish \ufffdbananas", 1),
                       doc["csv"].replace("133211", "133211,extra,extra", 1),
                       doc["csv"].replace(',"$0.72 / 1EA",', ',', 1)):
            raw.return_value = (broken.encode(), "text/csv", CSV_URL)
            partial = cli.request(ARGS)
            assert [r["store"] for r in partial["results"]] == ["Coles", "ALDI"]
            assert partial["meta"]["skipped_count"] == 1
        raw.return_value = ((doc["csv"] + extra).encode(), "text/csv", CSV_URL)
        page.return_value = doc["page"].replace("Split by Store", "Single")
        partial = cli.request(ARGS)
        assert len(partial["results"]) == 3 and partial["meta"]["full_basket_totals"]["ALDI"] == "3.78"
        assert partial["meta"]["partial"] and partial["meta"]["split_by_store_total"] is None
        assert cli.request(["Sydney", "missing"])["error"]["code"] == 2
        raw.return_value = (doc["csv"].encode(), "text/csv", CSV_URL)
        for old, new in (("$4.32", "$3.00"), ("2026-12-nsw", "2026-12-sa"),
                         ("<th>Region", "<th>Month"), ("1 everyday", "34 everyday")):
            page.return_value = doc["page"].replace(old, new)
            assert cli.request(ARGS)["error"]["code"] == 6
        page.return_value = doc["page"]
        day.return_value = date(2027, 3, 1)
        assert "Stale" in cli.request(ARGS)["meta"]["note"]
        for when in (date(2026, 12, 1),):
            day.return_value = when
            assert cli.request(ARGS)["error"]["code"] == 6
        day.return_value = date(2026, 12, 23)
        raw.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.request(ARGS)["error"]["retry_after"] == "60"
        raw.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        page.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("city_basket_flags_and_reconciliation")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
