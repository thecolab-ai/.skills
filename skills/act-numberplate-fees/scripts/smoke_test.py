#!/usr/bin/env python3
"""Exercise ACT numberplate fee tables offline and check the whole schedule live."""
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
    meta = run()["meta"]
    assert meta["total"] == meta["returned"] == 30 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] == "2026-07-01"
    exchange, = run(group="exchange")["results"]
    assert "both vehicles" in exchange["item"] and exchange["fee_aud"] == "$47.00"
    assert run(group="replacement")["results"][0]["fee_aud"] == "$52.70"
    remakes = run(group="remake")["results"]
    assert len(remakes) == 12 and "already own" in remakes[8]["item"] and remakes[8]["fee_aud"] == "$180.60"
    assert run(group="sequence")["results"][1]["fee_aud"] == "$745.50"
    storage, = run(group="storage")["results"]
    assert storage["fee_aud"] == "$16.10" and "minimum of two months" in storage["item"]
    transfers = run(group="transfer")["results"]
    assert transfers[3]["fee_aud"] == "Nil fee" and transfers[4]["fee_aud"] == "$713.00"
    assert run(group="rack")["results"][1]["fee_aud"] == "$94.50"
    slogan = run(group="slogan")["results"][0]
    assert "not available" in slogan["section"] and slogan["fee_aud"] == "Nil"
    row = re.findall("<tr>.*?</tr>", parts[5])[1]
    assert "$52.70" in row
    rule = '<style>.withdrawn-fee {text-decoration-line:line-through}</style>'
    withdrawn = row.replace("$52.70", '<span class="withdrawn-fee">$52.70</span>')
    assert run(data=rule + page.replace(row, withdrawn))["meta"]["skipped_count"] == 1
    mixed = row.replace("<tr>", "<TR>").replace("</tr>", "</tR>").replace("<td ", "<TD ")
    assert run(data=page.replace(row, mixed))["meta"]["returned"] == 30
    orphan = row.removeprefix("<tr>").removesuffix("</tr>")
    m = run(data=page.replace(row, orphan))["meta"]
    assert m["returned"] == 29 and m["partial"] and m["skipped_count"] == 1
    assert "remake" in m["skipped"][0] and "Standard size" in m["skipped"][0]
    run(6, data=page.replace(row, "<template>" + row + "</template>"))
    run(6, data=page.replace('<th id="', '<th data-id="', 1))
    for tag in ("template", "script", "style"):
        invisible = row.replace("$52.70", f"<{tag}>$52.70</{tag}>")
        damaged = run(data=page.replace(row, invisible))
        assert damaged["meta"]["skipped_count"] == 1, tag
        assert damaged["meta"]["partial"]
    for broken in (row.replace("$52.70", ""), row.replace("<tr>", "<tr hidden>"),
                   row.replace(' headers="', ' headers="wrong" data-headers="'),
                   row + row.replace("$52.70", "unreadable"),
                   row.replace("$52.70", "<del>$52.70</del>"), row.replace("Standard", "Sta\ufffdman"),
                   row.replace("r1c2", "r1c1"), row + row.replace("$52.70", "$99.00")):
        m = run(data=page.replace(row, broken))["meta"]
        assert m["returned"] == 29 and m["partial"] and m["skipped_count"] == broken.count("<tr")
    m = run(data=page.replace(row, "<!--" + row + "-->"))["meta"]
    assert m["total"] == 29 and not m["partial"]
    for i, group in enumerate(cli.GROUPS):
        table = parts[2 * i + 1]
        heading, body = table.split("<tbody>")
        damaged = page.replace(table, heading + "<tbody>" + body.replace("<tr>", "<tr hidden>"))
        run(6, group, data=damaged)
        m = run(data=damaged)["meta"]
        assert m["partial"] and m["returned"] == 30 - body.count("<tr>")
    run(2, "unknown")
    run(3)
    for bad in ("", page[:-8], page.replace("2026", "2027"),
                page.replace("Exchange of numberplates", "Rate"), page.replace("</tr>", "", 2),
                page.replace("subject to change", "<s>subject to change</s>"), page.replace("Numberplate storage", ""),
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
        print("[PASS]", len(data["results"]), "fees", data["meta"]["latest_data"], data["meta"]["skipped"])
