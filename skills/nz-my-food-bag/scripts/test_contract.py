#!/usr/bin/env python3
"""Check binding and freshness of weekly menus without a network."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = ROOT / "tests/fixtures"
    page = (fixtures / "menu.html").read_text(encoding="utf-8")
    raw = (fixtures / "menu.json").read_text(encoding="utf-8")

    def run(args="gourmet", code=0, source=page, data=raw, year=2026, final=cli.PAGE, products=cli.PRODUCTS,
            partial=False, skipped=(), bad_byte=False):
        output = io.StringIO()
        layout, meals = json.loads(data)
        payload = json.dumps(meals).encode()
        if bad_byte:
            payload = payload.replace(b"Example soup", b"Example s\xffup")
        replies = [(source.encode(), "text/html", final) if isinstance(source, str) else source,
                   (json.dumps(layout).encode(), "application/json", cli.LAYOUT),
                   (payload, "application/json", products)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), \
                patch.object(cli.nztime, "now", return_value=datetime(year, 12, 24)), redirect_stdout(output):
            actual = cli.main([*args.split(), "--json"])
        result = json.loads(output.getvalue().encode("utf-8"))
        assert actual == code, result
        meta = result["meta"]
        assert meta["source_url"] == cli.PAGE and meta["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
            return result["error"]
        if skipped:
            assert meta["partial"] and meta["skipped_count"] == len(skipped)
            assert [x["meal"] for x in meta["skipped"]] == list(skipped)
            assert all(x["week"] == "2027-01-03" for x in meta["skipped"])
            assert meta["listed"] == meta["total"] == len(result["results"])
            return result["results"]
        assert meta["week_counts"] == {"2027-01-03": 2, "2027-01-10": 0 if partial else 1}
        if partial:
            assert meta["partial"] and "2027-01-10" in meta["note"]
        assert meta["listed"] == (2 if partial else 3) and meta["total"] == len(result["results"])
        assert meta["paging_complete"] and meta["latest_data"] == "2027-01-10"
        assert ("Past menu dates" in meta["note"]) == (year == 2027)
        return result["results"]

    data = json.loads(raw)
    weeks = data[1]["data"]["allProductDb"]["edges"][0]["node"]["recipeCollections"][0]["collections"]
    # The live preview repeats the same NZ week with and without its offset.
    weeks.append(dict(weeks[-2], date="2027-01-03T00:00:00"))
    assert len(run(data=json.dumps(data))) == 3
    weeks[-1]["recipes"] = []
    run(code=6, data=json.dumps(data))
    weeks.pop()
    run(code=6, source="<!--" + page + "-->")

    def empty(args):
        for flags in (["--json"], []):
            with patch.object(cli.nztime, "now") as clock, patch.object(
                    cli.nzfetch, "fetch_bytes", side_effect=[
                        (page.encode(), "text/html", cli.PAGE),
                        (json.dumps(data[0]).encode(), "application/json", cli.LAYOUT),
                        (json.dumps(data[1]).encode(), "application/json", cli.PRODUCTS)
                    ]), redirect_stdout(io.StringIO()) as out:
                clock.return_value = datetime(2026, 12, 24)
                assert cli.main(["gourmet", *args, *flags]) == 0, out.getvalue()
                assert "No meals listed" in out.getvalue()
                if flags:
                    assert json.loads(out.getvalue())["results"] == []

    weeks[-1]["recipes"] = []
    empty(["--week", "2027-01-10"])
    assert len(run(data=json.dumps(data), partial=True)) == 2
    assert len(run("gourmet --week 2027-01-03", data=json.dumps(data), partial=True)) == 2
    run("gourmet --search missing", 6, data=json.dumps(data))
    weeks[-2]["recipes"] = []
    empty([])
    weeks[-1]["error"] = "Unavailable"
    run(code=6, data=json.dumps(data))
    run(code=6, final=cli.BASE)
    run(code=6, products=cli.LAYOUT)
    run(final=cli.PAGE + "/")

    assert len(run()) == 3
    assert run("gourmet --search SOUP --week 2027-01-10") == [
        {"week": "2027-01-10", "meal": "Sample soup"}]
    for args in ("fake", "gourmet --week xxx", "gourmet --week 2026-12-27", "gourmet --search hidden"):
        run(args, 2)
    for old in ("</html>", "3593756770", "RecipeWeekSelector-tab-text", "My Gourmet Bag"):
        run(code=6, source=page.replace(old, "missing", 1))
    run(code=6, source=page + '<a rel="next">')
    run(code=6, source=page.replace("</html>", "<link rel = next></html>"))
    for old, new in (('"demo"}]', '"changed"}]'), ("recipeCollections", "new"), ("Sunday 3 Jan", "other"),
                     ("+13:00", "+12:00"), ("01-03", "01-04"), ("recipes", "changed")):
        run(code=6, data=raw.replace(old, new))
    duplicate = raw.replace('"rid": 3', '"rid": 2')
    assert len(run(data=duplicate, skipped=["Example soup", "Demo salad"])) == 1
    run("gourmet --week 2027-01-03", 6, data=duplicate)
    assert len(run(bad_byte=True, skipped=[None])) == 2
    assert len(run(data=raw.replace("Example soup", r"Example s\ud800up"), skipped=[None])) == 2
    for bad in (None, {}, {"rid": 2, "name": ""}, {"name": "Lost", "rid": []}):
        sample = json.loads(raw)
        meals = sample[1]["data"]["allProductDb"]["edges"][0]["node"]["recipeCollections"][0]["collections"][1]["recipes"]
        meals[0] = bad
        meals[1].update(isDefaultChoice=False, surcharge=2.99)
        broken = json.dumps(sample)
        rows = run(data=broken, skipped=[(bad or {}).get("name") or None])
        assert rows[0] == dict(week="2027-01-03", meal="Demo salad", is_default_choice=False, surcharge=2.99)
        assert len(rows) == 2
        run("gourmet --search missing", 6, data=broken)
        run("gourmet --search missing --week 2027-01-10", 2, data=broken)
    sample = raw.replace('"rid": 3', '"rid": 3, "isDefaultChoice": true, "surcharge": 0')
    row = run("gourmet --search Dēmō–salad", data=sample)[0]
    assert row["is_default_choice"] and row["surcharge"] == 0
    layout, products = json.loads(sample.replace("Example soup", ""))
    replies = [(page.encode(), "html", cli.PAGE), (json.dumps(layout).encode(), "json", cli.LAYOUT),
               (json.dumps(products).encode(), "json", cli.PRODUCTS)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["gourmet"]) == 0
    assert "Skipped 2027-01-03 position 1" in out.getvalue() and "default — surcharge 0" in out.getvalue()
    assert len(run(year=2027)) == 3
    run(code=4, source=cli.nzfetch.Blocked("challenge"))
    run(code=5, source=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["retry_after"] == "30"



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("weekly_menus")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
