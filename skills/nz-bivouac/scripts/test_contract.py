#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, STORE, check_fixture


def run(args, code, page=PAGE):
    output = StringIO()
    with patch.object(cli, "fetch_reply", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    for final, code in ((cli.BASE + "store-locator/", 0), (cli.BASE + "gear-hire", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(STORE.encode(), "text/html", final)):
            assert cli.lookup(["store"]).get("error", {}).get("code", 0) == code
    search = ["hire"]
    assert run(search + ["kit"], 0)["meta"]["paging_complete"]
    run(["store", "Unknown"], 2, STORE)
    run(search + ["  "], 2)
    run(["store", " ’ "], 2, STORE)
    run(["hire", "–"], 2)
    run(search + ["missing"], 2)
    assert run(["store", "0000"], 0, STORE)["meta"]["timezone"] == "Pacific/Auckland"
    assert not cli.stores(STORE, cli.date(2026, 1, 14))[0]["exceptions"]
    try:
        cli.stores(STORE.replace("Closed for repairs", "TBC"), cli.date(2026, 1, 10))
    except ValueError:
        pass
    else:
        raise AssertionError("unverified closure")
    for old, new in (("09:00", "24:00"), ("Monday", "Friday"), ("2026-01-12", "2025-01-12"),
                     ("false", "null"), ("store-card-address", "card"), ("</html>", "")):
        run(["store"], 6, STORE.replace(old, new))
    for old, new in (("ONE DAY", "DAILY"), ("$12", "n/a"), ("NZD", "AUD"), ("<tr>", "<th>")):
        run(search, 6, PAGE.replace(old, new))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


def check_partial():
    assert run(["hire", "sample kit"], 0)["results"][0]["name"] == "Sample (Kit)*"
    run(["hire", "(),"], 2)
    extra = "<tr><td>Probe, Pack &amp; Axe</td><td>$15</td><td>$65</td></tr>"
    page = PAGE.replace("</tbody>", extra + "</tbody>")
    assert run(["hire", "probe pack and axe"], 0, page)["results"][0]["deposit_nzd"] == "65"
    for replacement in ("n/a", "<del>$12</del>", "$12</td><td>$15", "<span hidden>$12</span>"):
        broken = page.replace("$12", replacement)
        data = run(["hire"], 0, broken)
        assert [r["name"] for r in data["results"]] == ["Probe, Pack & Axe"]
        assert data["meta"]["partial"] and data["meta"]["total"] == 2
        assert data["meta"]["skipped"] == ["hire row 1 Sample (Kit)*"]
        assert "Sample" in run(["hire", "sample"], 6, broken)["error"]["message"]
    assert run(["hire"], 0, page.replace(extra, extra * 2))["meta"]["skipped_count"] == 2
    run(["hire"], 6, "<!--" + PAGE + "--></html>")

    card, rest = STORE.split("<script", 1)
    opening, tail = rest.split(">", 1)
    raw, closing = tail.split("</script>")
    sample, = json.loads(raw)["stores"]
    second = dict(sample, name="Second", phone="123", address_line1="Other Road")
    other = card.replace("Sample", "Second").replace("Test Road", "Other Road").replace("Phone: 000", "Phone: 123")

    def directory(items, cards=other + card):
        return cards + "<script" + opening + ">" + json.dumps({"stores": items}) + "</script>" + closing

    rows = run(["store", "demo example city"], 0, directory([sample, second]))["results"]
    assert rows[0]["address"] == "Test Road, Demo 0000"
    assert rows[0]["listed_address"] == "Test Road, Demo, Example City 0000"
    assert rows[1]["listed_address"].startswith("Other Road")
    for broken in (directory([sample, dict(second, phone="999")]), directory([sample, second], card),
                   directory([sample, dict(second, address_line2="West 9999")]),
                   directory([sample, second], other.replace("Demo,", "West,") + card),
                   directory([sample, dict(second, openingHoursSpecification=None)]),
                   directory([sample, dict(second, specialOpeningHoursSpecification={})]),
                   directory([sample, dict(second, specialOpeningHoursSpecification=[{}])])):
        data = run(["store"], 0, broken)
        assert data["results"] == rows[:1]
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"] == ["store 2 Second"]
        assert "Second" in run(["store", "second"], 6, broken)["error"]["message"]
        with patch.object(cli, "fetch_reply", return_value=broken), redirect_stdout(StringIO()) as out:
            assert cli.main(["store"]) == 0
        assert "Partial. Skipped 1 store 2 Second" in out.getvalue() and "Example City" in out.getvalue()
    assert run(["store"], 0, directory([sample]))["meta"]["skipped"] == ["missing store data Second"]
    assert run(["store"], 0, directory([sample, None]))["meta"]["skipped"] == ["store 2 unnamed"]
    run(["store"], 6, STORE.replace("<h2>", "<h4>"))


def check_table_boundaries():
    # A template string in JavaScript must not swallow the currency declaration.
    script = '<script>const text = "<template>";</script>'
    assert run(["hire"], 0, script + PAGE.replace("<table ", "<template></template><table "))["results"]
    for page in (PAGE.replace("<table ", "<table hidden "), PAGE.replace("<tbody>", '<tbody style="display:none">'),
                 PAGE.replace("<table ", "<script><table ").replace("</table>", "</table></script>"),
                 PAGE.replace("ONE DAY", "<s>ONE DAY</s>"), PAGE.replace("DEPOSIT", "DEPOSIT</td><td>OTHER"),
                 PAGE.replace("</tbody>", "<td>Another</td><td>$15</td><td>$60</td></tbody>"),
                 PAGE.replace("</html>", "<a rel='next'>Next</a></html>"),
                 "<template>" + PAGE + "</template>"):
        run(["hire"], 6, page)


def check_empty():
    empty = STORE[STORE.index("<script"):].split('"stores":')[0] + '"stores":[]}</script></html>'
    run(["store"], 6, empty)
    for bad in (empty.replace("[]", "null"), STORE.replace("store-card-address", "other"),
                empty.replace("</html>", "<a rel='next'></a></html>"), empty.replace("</html>", "Unavailable</html>")):
        run(["store"], 6, bad)


if __name__ == "__main__":
    check_table_boundaries()
    check_partial()
    check_empty()
    assert cli.datetime(2027, 1, 1, tzinfo=cli.NZ).tzname() == "NZDT"
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["hire rate and deposit", "store exceptions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
