#!/usr/bin/env python3
"""Offline ABN Lookup contract checks."""
import io
import json
import sys
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


MISSING = (ROOT / "tests/fixtures/not-found.html").read_text()


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)

        def run(page, abn="88 000 005 765", final=None, names=False):
            url = cli.ROOT + "ABN/View?abn=" + "".join(abn.split())
            reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final or url)
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
                result = cli.run([abn, "--json"] + (["--business-names"] if names else []))
                if fetch.called:
                    assert fetch.call_args.kwargs["allowed_hosts"] == {"abr.business.gov.au"}
                    assert fetch.call_args.args[0] == url
                return result

        result = run(sample)
        row, = result["results"]
        assert row["abn_status"] == "Cancelled from 30 Nov 2026"
        assert row["gst"] == "Not currently registered for GST"
        assert row["main_business_location"] == "VIC 3000"
        assert row["abn_last_updated"] == "2026-12-04"
        assert result["meta"]["latest_data"] == "2026-12-23"
        assert result["meta"]["retrieved_at"].endswith("Z")
        print("[PASS] fixture cancelled ABN and GST non-registration")

        active = sample.replace("Cancelled", "Active").replace(
            "Not currently registered for GST", "Registered from 01&nbsp;Dec&nbsp;2026")
        active = active.replace("KNIGHT FRANK (NSW) PTY LTD", "<span>A &amp; B</span>")
        row, = run(active)["results"]
        assert row["gst"] == "Registered from 01 Dec 2026" and row["entity_name"] == "A & B"
        print("[PASS] fixture active registration and entities")

        assert run(active, "88\u202f000\u00a0005 765")["results"] == [row]
        assert run(active, "88 000 005 76x")["error"]["code"] == 2
        names = """<table><caption>Business name(s) <span>help</span></caption>
            <tr><td colspan="2">Introduction</td></tr>
            <tr><th>Business name</th><th>From</th></tr>
            <tr><td><a>One &amp; Two</a></td><td>12&nbsp;Dec&nbsp;2023</td></tr>
            <tr><td>Ōtautahi Café</td><td>01 Feb 2020</td></tr></table>"""
        legacy = names.replace("Business name", "Trading name")
        page = active + legacy + names
        assert run(page)["results"] == [row]
        registered = run(page, names=True)["results"][0]["business_names"]
        assert registered == [{"name": "One & Two", "from_date": "2023-12-12"},
                              {"name": "Ōtautahi Café", "from_date": "2020-02-01"}]
        reply = (page.encode(), "text/html", cli.ROOT + "ABN/View?abn=88000005765")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["88000005765", "--business-names"]) == 0
        assert out.getvalue().count("Business name: Ōtautahi Café from 2020-02-01") == 1
        partial = run(page.replace("12&nbsp;Dec", "32&nbsp;Dec"), names=True)
        assert partial["results"][0]["business_names"] == registered[1:]
        assert "Skipped 1" in partial["meta"]["warning"] and "row 1" in partial["meta"]["warning"]
        unknown = run(active + legacy, names=True)
        assert unknown["results"][0]["business_names"] is None and "unknown" in unknown["meta"]["warning"]
        for incomplete in (page + '<a rel="next" href="?page=2">More</a>',
                           page.removesuffix("</table>")):
            assert run(incomplete)["results"] == [row]
            assert run(incomplete, names=True).get("error", {}).get("code") == 6
        malformed = page.replace("<td>Ōtautahi", "<td>Wrong<td>Ōtautahi")
        one = run(malformed, names=True)["results"][0]
        assert one["business_names"] == registered[:1] and one["skipped_business_name_rows"] == ["row 2"]
        unreadable = names.replace("12&nbsp;Dec", "32&nbsp;Dec").replace("01 Feb", "31 Feb")
        for bad in (page + names, page.replace(">From<", ">Date<"), active + unreadable,
                    active + names.replace("2020</td></tr>", "2020</td>")):
            assert run(bad, names=True)["error"]["code"] == 6
        print("[PASS] copied ABNs and optional registered names, separate from trading names")

        assert "one day old" in run(sample.replace("23&nbsp;Dec", "10&nbsp;Dec"))["meta"]["warning"]
        for old, new in (("765", "760"), ("ABN status:", "New:"), ("</tbody>", "<tr><th>Entity type:</th><td>X</td></tr>"),
                         ("</ul>", ""), ("Cancelled", "Pending"),
                         ("Not currently registered for GST", ""), ("30&nbsp;Nov", "31&nbsp;Nov")):
            bad = run(sample.replace(old, new))
            assert bad["error"]["code"] == 6 and bad["results"] == []
        assert run("<h1>Invalid ABN</h1>")["error"]["code"] == 2
        assert run(sample, "1234")["error"]["code"] == 2
        print("[PASS] fixture invalid number, mismatched, truncated, stale and changed source")

        missing = MISSING
        paged = missing.replace("</html>", '<a rel = "next" href="?page=2">More</a></html>')
        assert run(paged, "10000000000")["error"]["code"] == 6
        for final in (cli.ROOT, cli.ROOT + "ABN/View", cli.ROOT + "ABN/View?abn=88000005765",
                      cli.ROOT + "ABN/View?abn=10000000000&abn=88000005765"):
            assert run(missing, "10000000000", final)["error"]["code"] == 6
        assert run(missing + "Maintenance", "10000000000")["error"]["code"] == 6
        result = run(missing, "10000000000")
        assert "None listed" in result["meta"]["warning"]
        assert result["results"] == []
        assert run(missing)["error"]["code"] == 6
        assert run(missing.split("<h2>")[0], "10000000000")["error"]["code"] == 6
        print("[PASS] fixture not found, wrong number and incomplete notice")

        assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
        assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
        err = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]
        assert err["code"] == 4 and err["retry_after"] == "60"
        print("[PASS] fixture blocked, unavailable and rate limited requests")


def check_empty():
    reply = (MISSING.encode(), "text/html", cli.ROOT + "ABN/View/?abn=10000000000")
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["10000000000", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
