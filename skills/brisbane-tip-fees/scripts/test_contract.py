#!/usr/bin/env python3
"""Offline regression checks for damaged vehicle tables and service errors."""
import json
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, PAGE, NOW, fixture
from contract_test import audit_skill


def check_members():
    members = (Path(__file__).parents[1] / "tests/fixtures/members.html").read_text()
    intro = PAGE.split("<h4>Demolition")[0]
    page = intro + members + "</html>"

    def lookup(source, stream="daia"):
        with patch.object(cli, "fetch_text", return_value=source):
            return cli.lookup(["--stream", stream, "--json"])

    doc = lookup(page)
    m = doc["meta"]
    assert m["returned"] == m["total_expected"] == 4 and not m["partial"]
    assert "cannot use" in m["voucher_notes"] and "uncontaminated" in m["voucher_notes"]
    assert m["latest_data"] == "2026-06-22T04:16:46Z"
    small, large = doc["results"]
    assert "and under" in small["vehicle"] and "more than" in large["vehicle"]
    assert [r["fee"] for r in small["rates"]] == ["$15.30", "$25.35", "$101.25"]
    assert large["rates"][0]["fee"] == "$101.25" and "Willawong" in large["conditions"]
    assert lookup(page.replace("4.5-tonne", "4.5–tonne"))["meta"]["returned"] == 4
    with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--stream", "daia"]) == 0
    assert "$25.35" in out.getvalue() and "excluded" not in out.getvalue()
    assert lookup(page, "domestic")["results"] == lookup(PAGE, "domestic")["results"]
    more = f'<a href="{cli.URL}?sort=name&amp;page=2">2</a>'
    for stream in ("domestic", "daia"):
        assert lookup(page.replace("</html>", more + "</html>"), stream)["error"]["code"] == 6
    for unexpected in ("<p>New rate: $99.00</p>", "</li>"):
        assert lookup(page.replace("</ul>", unexpected + "</ul>", 1))["error"]["code"] == 6
    extra = lookup(page.replace("</ul>", "<li>Other member band: TBC</li></ul>", 1))
    assert extra["meta"]["skipped_count"] == 1 and "Other member band" in extra["meta"]["issues"][0]
    new_row = "<tr><td>Other waste</td><td>Per load</td><td>TBC</td></tr>"
    extra = lookup(PAGE.replace("</tbody>", new_row + "</tbody>"), "domestic")
    assert extra["meta"]["skipped_count"] == 9 and "Other waste" in " ".join(extra["meta"]["issues"])
    for bad in ("TBC", "<del>$25.35</del>", "$25.35 each", "$25.35 $10", "<span hidden>$25.35</span>"):
        partial = lookup(page.replace("$25.35", bad))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "100 kg to 500 kg" in partial["meta"]["issues"][0] and partial["results"][1] == large
    for token in ("uncontaminated", "cannot use", "Willawong", "4.5-tonne", "</section>", "Fees for DAIA"):
        assert lookup(page.replace(token, ""))["error"]["code"] == 6
    assert lookup(page.replace("2026-", "2099-"))["error"]["code"] == 6
    assert "366 days" in lookup(page.replace("2026-", "2001-"))["meta"]["issues"][0]
    assert lookup("<!--" + page + "-->")["error"]["code"] == 6
    assert lookup(page + "<!--")["error"]["code"] == 6
    levy = "<p>Commercial fees include the Waste Disposal Levy.</p>"
    commercial = PAGE.replace("<h3>Commercial waste</h3>", "").replace("<h3>Domestic waste</h3>",
                               levy + "<h3>Domestic waste</h3><h3>Commercial waste</h3>")
    assert "Waste Disposal Levy" in lookup(commercial, "commercial")["results"][0]["conditions"]
    assert "Levy" not in lookup(PAGE.replace("<h3>Waste", levy + "<h3>Waste"), "domestic")["results"][0]["conditions"]


@patch.object(cli, "datetime", wraps=cli.datetime)
def checks(clock):
    clock.now.return_value = NOW
    fixture()
    check_members()
    url = cli.URL
    alternate = url + "/"
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (PAGE.replace(url, alternate).encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup(["--stream", "domestic"])
        assert result.get("error", {}).get("code", 0) == expected, result

    for before, after in (("$85.40", ""), ("$85.40", "<del>$85.40</del>"),
                          ("$85.40", "$85.40 per tonne"),
                          ("$85.40", "<span hidden>$85.40</span>"), ("$85.40", "$85.40</td><td>")):
        rows, issues = cli.fees(SAMPLE["table"].replace(before, after, 1), cli.LIGHT)
        assert issues and len(rows) == 7
        assert "100kg to 500kg" in issues[0] and cli.GENERAL in issues[0]
        assert rows[1]["fee"] == "$264.60" and rows[1]["waste_type"] == cli.GENERAL
        assert rows[2]["waste_type"] == cli.GREEN
    rows, issues = cli.fees(SAMPLE["table"].replace("100kg to 500kg", "500kg to 1000kg", 1), cli.LIGHT)
    assert issues and len(rows) == 6 and rows[1]["waste_type"] == cli.GREEN
    for missing in ("", "Other", "<del>Green waste only</del>"):
        rows, issues = cli.fees(SAMPLE["table"].replace(cli.GREEN, missing), cli.LIGHT)
        assert issues and not any(r["waste_type"] == cli.GREEN for r in rows)
        assert len(rows) == 5
    rows, issues = cli.fees(SAMPLE["table"].replace("plus $345.40 per tonne", ""), cli.LIGHT)
    assert issues and len(rows) == 7 and all(r["waste_type"] != cli.FOAM for r in rows)
    old, warnings, _ = cli.parse(PAGE.replace("2026-", "2001-"), "domestic", NOW)
    assert old and "366 days" in " ".join(warnings)
    with patch.object(cli, "fetch_text", return_value=PAGE.replace('</html>', '<a href="?page=2">Next</a></html>')):
        assert cli.lookup(["--stream", "domestic"])["error"]["code"] == 6
    for a, b in (("2026-", "2099-"), ("4.5 tonnes", ""),
                 (cli.LIGHT, "Unknown"), ("Load weight", "Time"), ("</tr>", ""),
                 ("<table", '<table style="text-decoration:line-through"'), ("</html>", ""),
                 ("</html>", '<a rel = "alternate next"></a></html>'), ("Nudgee", "")):
        try:
            cli.parse(PAGE.replace(a, b), "domestic", NOW)
        except ValueError:
            continue
        raise AssertionError(a)
    for attr in ("hidden", 'hidden="hidden"', 'aria-hidden="true"'):
        page = PAGE.replace("You can use a maximum", f"<li {attr}>You can use a maximum")
        page = page.replace("conditions. You can", "conditions.</li> You can")
        try:
            cli.parse(page, "domestic", NOW)
        except ValueError as exc:
            assert "voucher" in str(exc)
        else:
            raise AssertionError("Hidden voucher limit returned")
    args = ["--stream", "commercial"]
    with patch.object(cli, "fetch_text", return_value="") as fetch:
        assert cli.lookup(["--stream", "other"])["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.lookup(args)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        assert cli.lookup(args)["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(args)["error"]["code"] == 5


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("vehicle_tables")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
