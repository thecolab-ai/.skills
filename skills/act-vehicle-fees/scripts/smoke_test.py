#!/usr/bin/env python3
"""Check both schedules offline, then one Access Canberra page live."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    source = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    pages = {k: "<html><main>" + "".join(source[v]) + "</main></html>"
             for k, v in (("transfer", "registration"), ("inspection", "inspection"))}

    def run(topic, code=0, change=None, error=None, final=None):
        output = io.StringIO()
        page = pages.get(topic, "")
        if change:
            assert change[0] in page
            page = page.replace(*change)
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli, "ZoneInfo", return_value=timezone.utc,
                             side_effect=cli.ZoneInfoNotFoundError() if code == 3 else None), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=error,
                             return_value=(page.encode(), "text/html", final or cli.URLS.get(topic))):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main(["--json", topic]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URLS.get(topic, cli.BASE)
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and not data["results"]
        return data

    run("transfer", 6, final=cli.URLS["inspection"])
    run("transfer", 6, ("".join(source["registration"][3:-1]), ""))
    transfer = run("transfer")
    assert transfer["meta"]["latest_data"] == "2026-07-01" and "not refundable" in transfer["meta"]["conditions"]
    assert [r["fee_aud"] for r in transfer["results"]] == ["$51.70", "$139.50", "$118.80", "$60.20", "$71.50"]
    assert "14 days" in transfer["results"][1]["item"]
    check = run("inspection")
    assert check["meta"]["total"] == 10 and not check["meta"]["partial"]
    assert check["results"][8]["fee_aud"] == "Nil (Hume only)" and "within one month" in check["results"][5]["item"]
    for tag in ("script", "style"):
        run("transfer", 6, ("not refundable", f"<{tag}>not</{tag}> refundable"))
        for topic in ("transfer", "inspection"):
            run(topic, 6, ("1 July 2026", f"1 July <{tag}>2026</{tag}>"))
    run("transfer", 6, ("not refundable", ""))
    run("transfer", 6, ("not refundable", '<span style="visibility:collapse">not</span> refundable'))
    run("transfer", 6, ("extenuating circumstances", ""))
    run("other", 2)
    for topic, key in [("transfer", "registration"), ("inspection", "inspection")]:
        row = source[key][3]
        count = len(run(topic)["results"])
        for start in ("<main hidden>", '<div style="display:none"><div></div><main>',
                      '<main><section style="visibility: collapse">'):
            run(topic, 6, ("<main>", start))
        for link in ("<a rel = 'next' href='?page=2'>Next page</a>",
                     '<link REL="alternate NEXT" href="?page=2">', '<a rel=next>Next</a>'):
            run(topic, 6, ("</main>", link + "</main>"))
        assert not run(topic, change=("<main>", "<input hidden><div hidden></div><main>"))["meta"]["partial"]
        assert run(topic, change=(row, row.replace("tr>", "TR>")))["meta"]["returned"] == count
        for entry, result in zip(source[key][3:-1], run(topic)["results"]):
            blank = entry.replace(result["item"], "", 1)
            assert blank != entry
            m = run(topic, change=(entry, blank))["meta"]
            assert m["returned"] == count - 1 and m["partial"] and m["total"] == count, m
            assert m["skipped_count"] == 1 and len(m["unconfirmed_categories"]) == 1
            assert result["item"].startswith(m["unconfirmed_categories"][0])
            for replacement in ("", "<!--" + entry + "-->"):
                m = run(topic, change=(entry, replacement))["meta"]
                assert m["returned"] == count - 1 and m["partial"] and m["total"] == count, m
                assert len(m["skipped"]) == 1 and result["item"].startswith(m["skipped"][0].removeprefix("missing "))
            fee = result["fee_aud"]
            for tag in ("script", "style"):
                changed = entry.replace(fee, f"<{tag}>{fee}</{tag}>")
                d = run(topic, change=(entry, changed))
                assert result not in d["results"] and d["meta"]["skipped_count"] == 1
        pair = "".join(source[key][3:5])
        first = run(topic)["results"][0]["item"]
        m = run(topic, change=(pair, row.replace(first, "")))["meta"]
        assert m["total"] == count and m["skipped_count"] == len(m["unconfirmed_categories"]) == 2
        m = run(topic, change=(row, row.replace(first, "Renamed category")))["meta"]
        assert m["partial"] and m["total"] == m["returned"] == count
        assert m["skipped_count"] == 0 and len(m["unconfirmed_categories"]) == 1
        for broken in (row.replace("r1c1", "r1c2"), row.replace("$", ""), row.replace("$", "\ufffd"),
                       row.replace("<tr>", "<tr hidden>"), row[4:-5], row + row, "<del>" + row + "</del>"):
            m = run(topic, change=(row, broken))["meta"]
            assert m["returned"] == count - 1 and m["partial"] and m["skipped_count"] > 0, broken
        for bad in [("2026", "2027"), (">Fee<", ">Amount<"), ("</html>", ""),
                    ("</html>", '<a rel="next">Next</a></html>'), ("<tbody>", "<tbody hidden>")]:
            run(topic, 6, bad)
        run(topic, 3)
        run(topic, 4, error=cli.nzfetch.Blocked("403"))
        run(topic, 5, error=cli.nzfetch.FetchError("timeout"))
        assert run(topic, 4, error=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"


if __name__ == "__main__":
    exercise_fixtures()
    data = cli.lookup("transfer")
    print("PASS", len(data["results"]), "transfer fees", data["meta"]["latest_data"], data["meta"]["skipped"])
