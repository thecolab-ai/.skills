#!/usr/bin/env python3
"""Verify directory and map agreement, development labels, filters and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ARGS = ["Auckland", "--option", "dementia"]


def fixture(records=FIX["records"]):
    return ('<html><title>Retirement Villages</title>' + FIX["options"]
            + '<script type="application/json">' + json.dumps(records) + '</script>'
            + "".join(reversed(FIX["cards"])) + "</html>")


def check(reply, code=0, args=ARGS, final=cli.DIRECTORY):
    out = io.StringIO()
    if isinstance(reply, str):
        reply = reply.encode(), "text/html", final
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.DIRECTORY)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    page = fixture()
    result = check(page)
    assert result["meta"]["scanned"] == result["meta"]["total"] == 2
    assert result["meta"]["directory_updated"] is None
    ordinary, planned = result["results"]
    assert ordinary["development_label"] is None and ordinary["address"].endswith("0626")
    assert planned["development_label"] == "Planned Village" and planned["name"] == "Karaka"
    region = page.replace("Auckland", "Hawke's Bay")
    assert check(region, args=["Hawke’s   Bay"])["meta"]["total"] == 2
    updated = check(page.replace("Planned Village", "Coming Soon"))
    assert updated["results"] == [ordinary, dict(planned, development_label="Coming Soon")]
    conflict = page.replace("Planned Village", "Coming Soon", 1)
    partial = check(conflict)
    assert partial["results"] == [ordinary] and partial["meta"]["scanned"] == 2
    assert partial["meta"]["skipped_count"] == 1 and "Karaka" in partial["meta"]["note"]
    assert "Karaka" in check(conflict, 6, ["Karaka"])["message"]
    check("Service unavailable" + page, 6)
    assert check(page, args=["Auckland", "--option", "Assisted Living"])["results"] == [ordinary, planned]
    assert check(page, args=["Auckland", "--option", "“Pālliative–Care”"])["results"] == [ordinary, planned]
    phone = '<a class="card__info-link" href="callto://09%20555%200100">09&nbsp;555 0100</a>'
    with_phone = page.replace("</h3>", "</h3>" + phone, 1)
    assert check(with_phone)["results"][0]["phone"] == "09 555 0100"
    assert check(with_phone.replace("555 0100", "555 0101"))["results"][0]["phone"] is None
    assert check(with_phone.replace("09%20555%200100", "095550100"))["results"][0]["phone"] == "09 555 0100"
    short = with_phone.replace("09%20555%200100", "0 1 2 3 4").replace("09&nbsp;555 0100", "0 1 2 3 4")
    assert check(short)["results"][0]["phone"] is None
    shared = page.replace("/auckland/bert-sutcliffe", "/auckland/karaka")
    check(shared, 6, ["Bert Sutcliffe"])
    repeated = page.replace("</html>", FIX["cards"][1] + "</html>")
    assert check(repeated)["results"] == [planned]
    check(repeated, 6, ["Bert Sutcliffe"])
    assert check(page, args=["0626"])["results"] == [ordinary]
    assert check(page, args=["Auckland", "--option", "townhouse"])["results"] == [planned]
    assert check(page, args=["bīrkenhead"])["results"] == [ordinary]
    assert check(fixture([*FIX["records"], {"hidden": True}]))["meta"]["total"] == 2
    check(page.replace("option_apartment", "other"), 6)
    check(page.replace("</html>", ""), 6)
    for old, new in ((" Planned Village ", ""), ('class="card__link"', 'class="link"'),
                     ("hospital,dementia", "hospital"), ("0626", "0123")):
        mixed = check(page.replace(old, new, 1))
        assert mixed["meta"]["total"] == 1 and mixed["meta"]["skipped_rows"]
    assert check(page.replace("Karaka", "&nbsp;"))["results"] == [ordinary]
    assert check(fixture([None, *FIX["records"]]))["meta"]["skipped_rows"] == ["map row 1"]
    check(fixture([]), 6)
    assert check(fixture(FIX["records"][:1]))["results"] == [planned]
    check(fixture(FIX["records"] * 2), 6)
    check("", 6)
    for args in (["626"], ["missing"], [" "], ["Auckland", "--page", "2"],
                 ["Auckland", "--option", "other"], ["0626", "--option", "townhouse"]):
        check(page, 2, args)
    check(cli.nzfetch.Blocked("challenge"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(limited, 4)["retry_after"] == "60"


def check_empty_listing():
    for records in ([], [{"hidden": True}]):
        empty = fixture(records).split("</script>")[0] + "</script></html>"
        outcome = check(empty)
        assert outcome["results"] == [] and "No villages listed" in outcome["meta"]["note"]
        check(empty.replace("</html>", "unavailable</html>"), 6)
    check(fixture().replace('class="card"', 'class="other"'), 6)
    check(fixture().replace("</html>", "<a rel='next'></a></html>"), 6)
    check('<link rel="alternate next" href="/2">' + fixture(), 6)
    check(fixture().replace("<html>", "<html><template>").replace("</html>", "</template></html>"), 6)
    check(fixture(), final=cli.DIRECTORY + "/")
    check(fixture(), 6, final=cli.SITE)


if __name__ == "__main__":
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("visible villages, labels, filters, map agreement and errors")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
