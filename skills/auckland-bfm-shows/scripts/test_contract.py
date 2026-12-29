#!/usr/bin/env python3
"""Check both views of the weekly timetable without network access."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def week():
    headings = "".join(f'<th class="th-{day[:3].lower()}">{day}</th>' for day in ("Time", *cli.DAYS))
    # Synthetic overnight slot repeated across the week, plus two real conflicting fragments.
    grid = ('<td class="td-day-mon td-time-11pm" colspan="7" rowspan="2">'
            '<div class="timefield-minical-times">11pm-1am</div>'
            '<a href="https://95bfm.com/show/t%C4%81#profile-show_details">Tā &amp; More</a></td>')
    card = ('<div  class="show show--82800"><div class="show--times">11pm - 1am</div>'
            '<div class="show--label"><a href="/show/t%c4%81">Tā &amp; More </a></div></div>')
    groups = []
    for day, short in zip(cli.DAYS, cli.SHORT):
        extra = SAMPLE["card"] if short == "wed" else ""
        groups.append(f'<div class="show-day show-day--{short}"><h3>{day}</h3>{extra}{card}</div>')
    return ('<html><title>Shows | 95bFM</title><table class="table table-striped sticky-enabled">'
            + headings + SAMPLE["grid"] + grid + '</table>'
            '<div id="block-views-custom-view-shows-mobile-block">' + "".join(groups)
            + '</div> <!-- /.block --></html>')


def reply(page, final=cli.URL):
    return page.encode(), "text/html", final


def checks():
    page = week()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page)) as fetch:
        for args in (["--day", "today"], ["--search", " "], ["--unknown"]):
            assert cli.run(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = reply(page, cli.BASE)
        assert cli.run([])["error"]["code"] == 6
        fetch.return_value = reply(page, cli.URL + "/")
        all_rows = cli.run([])
        assert len(all_rows["results"]) == all_rows["meta"]["total"] == 8
        assert all_rows["meta"]["paging_complete"] and not all_rows["meta"]["partial"]
        assert all_rows["meta"]["conflicts"] == 1
        assert all_rows["meta"]["retrieved_at"].endswith("Z")
        found = cli.run(["--day", "wednesday", "--search", "Ghost DJs"])
        row, = found["results"]
        assert row["conflict"] and row["start"] == "2am"
        assert [(x["view"], x["end"]) for x in row["listings"]] == [("grid", "5am"), ("list", "4am")]
        overnight, = cli.run(["--day", "Sunday", "--search", "TĀ & more"])["results"]
        show, = overnight["listings"]
        assert show["ends_next_day"] and show["view"] == "both" and show["end"] == "1am"
        assert cli.run(["--search", "missing"])["error"]["code"] == 2
        for bad in ("", page[:-10], page.replace("Sunday", "Monday"),
                    page.replace("</table>", '</table><a rel = "next" href="?page=2">Next</a>'),
                    page.replace("</table>", '</table><a rel="next">Next</a>'),
                    page.replace("timefield-minical-times", "unknown")):
            fetch.return_value = reply(bad)
            assert cli.run([])["error"]["code"] == 6
        for bad in (page.replace("2am - 4am", "2am - 14am"), page.replace("7200", "0"),
                    page.replace("Ghost DJ </a>", "Ghost D\ufffd </a>"),
                    page.replace("/show/graveyard-with-ghost-dj", "//example.invalid/path")):
            fetch.return_value = reply(bad)
            result = cli.run([])
            meta = result["meta"]
            assert "List Wednesday item 1" in meta["skipped"][0]
            assert result["results"][2]["listings"][0]["view"] == "grid"
            assert meta["partial"] and meta["skipped_count"] == 1
            assert meta["single_view"] == ["Wednesday 2am"] and meta["returned"] == 8
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        assert cli.run([])["error"]["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("blocked")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


def check_empty():
    from contextlib import redirect_stdout
    import io
    from contextlib import redirect_stderr
    broken = week().replace("2am - 4am", "2am - 14am").replace("2am-5am", "2am-15am")
    for flags in (["--json"], []):
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(broken)),
              redirect_stdout(out), redirect_stderr(err)):
            assert cli.main(["--search", "Graveyard", *flags]) == 6
        if flags:
            assert json.loads(out.getvalue())["meta"]["skipped_count"] == 2
        else:
            assert "Skipped entries" in err.getvalue()


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    report["checks"].append("weekly grid and list")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
