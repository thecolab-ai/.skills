#!/usr/bin/env python3
"""Exercise ACT parking fee tables offline and check the whole schedule live."""
import argparse
import io
import json
import re
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli


def exercise_fixtures():
    parts = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    page = "<html><main>" + "".join(parts) + "</main></html>"

    def run(code=0, group="all", data=page, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli, "ZoneInfo", return_value=timezone.utc,
                             side_effect=ZoneInfoNotFoundError() if code == 3 else None), \
                patch.object(cli, "fetch_text", return_value=data, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main(["--json", group]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    run(6, data=re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S))
    for link in ('<a href="?page=2">2</a>', '<link rel="alternate next" href="/more">'):
        run(6, data=page.replace("</html>", link + "</html>"))
    run(6, data=page.replace("</tbody>", "<td>orphan fee</td></tbody>", 1))
    meta = run()["meta"]
    assert meta["total"] == meta["returned"] == 25 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] == "2026-07-01" and "local signage" in meta["signage"]
    assert "2021" in meta["prepaid_conditions"] and "does not guarantee" in meta["prepaid_conditions"]
    short = run(group="short")["results"]
    assert short[0]["hourly_rate_aud"] is None and short[2]["maximum_fee_aud"] == "$7.00"
    city = run(group="city")["results"]
    assert city[0]["maximum_fee_aud"] == "$10.00" and "Batman Street" in city[2]["item"]
    assert city[2]["hourly_rate_aud"] == "$5.00 per hour until maximum fee reached"
    assert "Woden only" in run(group="town")["results"][-1]["item"]
    assert run(group="yarralumla")["results"][-1]["maximum_fee_aud"] == "$18.00"
    assert "Kingston only" in run(group="group")["results"][-1]["item"]
    assert run(group="prepaid")["results"][3]["ticket_fee_aud"] == "$338.00"
    row = re.findall("<tr>.*?</tr>", parts[3])[3]
    assert "Batman" in row
    run(6, data=page.replace(row, "<template>" + row + "</template>"))
    run(6, data=page.replace('<th id="', '<th data-id="', 1))
    for tag in ("template", "script", "style"):
        invisible = row.replace("$12.00", f"<{tag}>$12.00</{tag}>")
        damaged = run(data=page.replace(row, invisible))
        assert damaged["meta"]["skipped_count"] == 1, tag
        assert damaged["meta"]["partial"]
    for broken in (row.replace("$12.00", ""), row.replace("<tr>", "<tr hidden>"),
                   row.replace(' headers="', ' headers="wrong" data-headers="'),
                   row + row.replace("$12.00", "unreadable"),
                   row.replace("$12.00", "<del>$12.00</del>"), row.replace("Batman", "Bat\ufffdman"),
                   row.replace("r1c3", "r1c2"), row + row.replace("$12.00", "$99.00")):
        m = run(data=page.replace(row, broken))["meta"]
        assert m["returned"] == 24 and m["partial"] and m["skipped_count"] == broken.count("<tr")
    m = run(data=page.replace(row, "<!--" + row + "-->"))["meta"]
    assert m["total"] == 24 and not m["partial"]
    for i, group in enumerate(cli.GROUPS):
        table = parts[2 * i + 1]
        heading, body = table.split("<tbody>")
        damaged = page.replace(table, heading + "<tbody>" + body.replace("<tr>", "<tr hidden>"))
        run(6, group, data=damaged)
        m = run(data=damaged)["meta"]
        assert m["partial"] and m["returned"] == 25 - body.count("<tr>")
    run(2, "unknown")
    run(3)
    for bad in ("", page[:-8], page.replace("2026", "2027"),
                page.replace("Hourly rate", "Rate"), page.replace("</tr>", "", 2),
                page.replace("local signage", "<s>local signage</s>"), page.replace("does not guarantee", ""),
                page.replace("</html>", '<a rel="next">More</a></html>')):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(group="all"))
    except ZoneInfoNotFoundError:
        print("[SKIP] missing Australia/Sydney time zone data")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["results"]
        print("[PASS]", len(data["results"]), "rates", data["meta"]["latest_data"], data["meta"]["skipped"])
