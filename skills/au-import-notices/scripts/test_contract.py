#!/usr/bin/env python3
"""Exercise notice lookup against trimmed DAFF tables offline."""
import io
import json
import re
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import TODAY, ROOT, check_fixture, sample
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=source if isinstance(source, list) else [source]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def check_cli():
    page = sample(2026)
    with patch.object(cli, "today", return_value=TODAY):
        args = ["--search", "bmsb", "--limit", "1"]
        assert "31 days" in invoke(page.replace("17 December", "17 June"), 0)["meta"]["coverage"]
        first = invoke(page, 0, *args)
        assert invoke(page, 0, "--number", " 151 – 2026 ")["results"] == first["results"]
        assert invoke(page, 0, "--number", "1-2026")["results"][0]["number"] == "01-2026"
        older = (page.replace("2026", "2021").replace("17 December 2021", "17 December")
                 .replace("31 August 2021", "31 August, 2021").replace("11 August 2021", "11 August2021")
                 .replace("01-2021</td>", "01‑2021</td>"))
        archive = invoke(older, 0, "--year", "2021")["results"]
        assert [r["date"] for r in archive] == ["2021-12-17", "2021-08-31", "2021-08-11", "2021-01-02"]
        assert archive[0]["printed_date"] == "17 December" and archive[0]["year_from_index"]
        assert not archive[1]["year_from_index"] and archive[3]["url"].endswith("/2021/01-2021")
        damaged = older.replace("17 December", "0 December")
        partial = invoke(damaged, 6, "--number", "209-2021")
        assert partial["meta"]["skipped_count"] == 1 and "209-2021" in partial["meta"]["skipped"][0]
        with patch.object(cli, "fetch_text", return_value=damaged), patch("sys.stderr", new_callable=io.StringIO) as err:
            assert cli.main(["--number", "209-2021"]) == 6 and "209-2021" in err.getvalue()
        with patch.object(cli, "fetch_text", return_value=older), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--year", "2021"]) == 0 and "year from index" in out.getvalue()
        assert first["meta"]["total"] == 2 and first["meta"]["next_offset"] == 1
        assert first["results"][0]["number"] == "151-2026" and first["meta"]["partial"]
        last = invoke(page, 0, *args, "--offset", "1")
        assert last["meta"]["paging_complete"] and last["meta"]["next_offset"] is None
        assert last["results"][0]["number"] == "141-2026"
        old = invoke(sample(2025), 0, "--number", "207-2025")
        wrapped = sample(2025).replace("Italy (updated", "Italy<br>(updated").replace("June 2025", "June<br>2025")
        for term in ("Italy (updated", "Italy(updated"):
            result = invoke(wrapped, 0, "--year", "2025", "--search", term)
            assert result["results"] == old["results"]
        assert old["meta"]["unlinked"] == ["207-2025"] and old["meta"]["date_conflicts"] == ["85-2025"]
        later = sample(2025).replace("24 March 2024", "24 March 2026").replace("2025-12-23", "2026-12-23")
        conflict = invoke(later, 0, "--year", "2025")
        assert conflict["meta"]["latest_data"] == "2025-08-01" and conflict["meta"]["date_conflicts"] == ["85-2025"]
        assert conflict["results"][2]["date"] == "2026-03-24"
        unreadable = invoke(page.replace("Xylella", "Xyl\ufffdlla"), 0)
        assert unreadable["meta"]["skipped_count"] == 1 and len(unreadable["results"]) == 3
        absolute = page.replace('href="/', f'href="https://{cli.HOST}/')
        assert invoke(absolute, 0, *args)["results"] == first["results"]
        for link in ("https://example.org/209-2026", "/other", "", f"{cli.BASE}/2026/01-2026"):
            odd = page.replace("/biosecurity-trade/import/industry-advice/2026/209-2026", link)
            result = invoke(odd, 0)
            assert result["meta"]["invalid_links"] == ["209-2026"] and result["meta"]["partial"]
            assert result["results"][0]["url"] is None and result["results"][1]["url"]
        for odd in (page.replace("209-2026", "151-2026"), page.replace("2 January", ""),
                    page.replace("151-2026</td>", "</td>")):
            result = invoke(odd, 0)
            assert result["meta"]["skipped_count"] == 1 and result["meta"]["partial"]
            assert result["meta"]["listed"] == 4 and len(result["results"]) == 3
        assert 1 in invoke(page.replace("01-2026", "02-2026"), 0)["meta"]["missing_sequence_numbers"]
        miss = invoke(page, 2, "--search", "not present")
        assert miss["meta"]["listed"] == 4 and miss["meta"]["total"] == 0
        empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
        invoke(empty, 6)
        invoke(empty.replace("</tbody>", "unavailable</tbody>"), 6)
        invoke(page.replace("<tr", "<other"), 6)
        with patch.object(cli, "today", return_value=TODAY.replace(month=1, day=1)):
            january = empty.replace("2026-12-17", "2026-01-01")
            invoke(january, 6)  # December label contradicts the January timestamp.
            january = january.replace("17 December 2026", "1 January 2026")
            result = invoke(january, 0, "--search", "BMSB")
            assert result["results"] == [] and "No notices listed" in result["meta"]["coverage"]
            with patch.object(cli, "fetch_text", return_value=january), redirect_stdout(io.StringIO()) as out:
                assert cli.main([]) == 0
            assert cli.BASE in out.getvalue() and "No notices listed" in out.getvalue()
            invoke(january, 2, "--offset", "1")
            for bad in ("Unavailable", "<a rel='next'>Next</a>", "<td>Changed row</td>"):
                invoke(january.replace("</tbody>", bad + "</tbody>"), 6)
            invoke(january.replace("</tbody>", "<tr></tbody>"), 6)
            missing = cli.nzfetch.UnexpectedReply("HTTP 404")
            missing.status = 404
            fallback = invoke([missing, sample(2025)], 0)
            assert fallback["meta"]["requested_year"] == 2026 and fallback["meta"]["partial"]
            assert fallback["meta"]["archive_year"] == 2025 and "404" in fallback["meta"]["coverage"]
            miss = invoke([missing, sample(2025)], 2, "--search", "not present")
            assert miss["meta"]["source_url"].endswith("/2025")
            assert miss["meta"]["archive_year"] == 2025 and miss["meta"]["requested_year"] == 2026
            assert miss["meta"]["partial"] and "404" in miss["meta"]["coverage"]
            damaged = sample(2025).replace("2 January", "")
            partial = invoke([missing, damaged], 6, "--search", "not present")
            assert partial["meta"]["source_url"].endswith("/2025")
            assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["requested_year"] == 2026
            invoke(missing, 5, "--year", "2026")
            invoke(cli.nzfetch.Blocked("blocked"), 4)
        for invalid in [("--year", "2020"), ("--year", "2027"), ("--search", ""), ("--search", " ’ "),
                        ("--number", "1"), ("--number", "01-2026", "--year", "2025"),
                        ("--offset", "4"), ("--limit", "0"), ("--number", "222-2026")]:
            invoke(page, 2, *invalid)
        for bad in ("", page + "<link rel = 'next'>", sample(2025), page.split("</table>")[0], page.replace("No.", "Type"),
                    page.replace("2026-12-17", "2026-12-31"), page + '<a rel="next">'):
            invoke(bad, 6)
        invoke(cli.nzfetch.Blocked("blocked"), 4)
        invoke(cli.nzfetch.FetchError("timeout"), 5)
        limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
        assert limited["error"]["retry_after"] == "30"


def check_redirects():
    url = cli.BASE + "/2026"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
