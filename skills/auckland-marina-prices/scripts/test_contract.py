#!/usr/bin/env python3
"""Check price columns, stay bands and incomplete marina schedules."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args, final=None):
    if isinstance(page, str):
        site = args[0] if args[0] in cli.SITES else cli.marina_key(args[0])
        final = final or cli.SITES[site][1]
        page = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] in {site[1] for site in cli.SITES.values()} and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    check(None, 2, "other")
    check(None, 2, "gulf", "--table", "overnight")
    check(None, 2, "bayswater", "--table", "multi")
    for key in cli.SITES:
        page = fixture(key)
        data = check(page, 0, key)
        check(page, 6, key, final=cli.SITES[key][1] + "/elsewhere")
        meta = data["meta"]
        assert meta["paging_complete"] and "over a year" in " ".join(meta["warnings"])
        assert meta["total"] == meta["listed"] == len(data["results"])
        if key == "gulf":
            assert meta["latest_data"] == "2020-05-01" and meta["total"] == 18
            rows = check(page, 0, key, "--table", "mono")["results"]
            assert len(rows) == 9 and rows[-1]["long_term_daily"] == "$1/metre/day"
            assert rows[0]["short_term_daily"] == "$12"
            multi = check(page, 0, "“Gūlf Harbour Marina”", "--table", "Multi–hull")
            assert multi["results"] == data["results"][9:]
            assert check(page, 0, "Gulf Harbour", "--table", "monohull")["results"] == rows
            edits = [("<tr>", ""), ("Short term", "Weekly"), ("Multi-hull", "Mono-hull"), ("14 or more", "15 or more")]
            odd = [("$12", ""), ("$10", "$1..2"), ("$1/metre/day", "$1"), ("<td>$10</td>", "")]
            duplicate = page.replace("1 m", "2 m", 1)
            check(page.replace("8 m", "10 m", 1), 6, key)
            check(page.replace("</th></tr>", "</th>$90</tr>", 1), 6, key)
            assert check(duplicate.replace("$12", "TBC", 1), 0, key)["meta"]["skipped_count"] == 2
            check(page.replace("$12", "TBC").replace("$2/metre/day", "TBC"), 6, key)
            check(page.replace("</table>", "</table>$90", 1), 6, key)
        else:
            assert meta["latest_data"] == "2020-07-01" and meta["total"] == 27
            assert meta["conditions"][1].endswith("Included")
            rows = check(page, 0, key, "--table", "long")["results"]
            assert len(rows) == 23 and rows[-1]["thirty_days"] == "$1,200.00"
            assert data["results"][-1]["overnight"] == "$50.00"
            extra = ("Please note that all berth renters need to provide insurance and EWOF. "
                     "Berth rental is subject to availability and written approval. ")
            info = check(extra + page, 0, "Bāyswater Marina", "--table", "Long–term rates")
            assert info["results"] == rows and " ".join(info["meta"]["conditions"][-2:]) == extra.strip()
            edits = [("{start row}", ""), ("30 Days", "Month"), ("Metered", ""), ("bond", "")]
            odd = [("Cat", "Extra"), ("$50.00", ""), ("$1,200.00", "$1,20.00")]
            duplicate = page.replace("2 Cat", "1 Cat", 1)
            for old, new in (("2 Cat", "1.0 Cat"), ("2m – 3m", "1.0m – 2m")):
                assert check(page.replace(old, new, 1), 0, key)["meta"]["skipped_count"] == 2
            for old, new in (("1 Cat", "0 Cat"), ("1m – 2m", "4m – 2m"), ("1m – 2m", "1m – 1m")):
                assert check(page.replace(old, new, 1), 0, key)["meta"]["skipped_count"] == 1
            paperwork = ("You will be required to present an insurance certificate prior to acceptance. "
                         "You will be required to provide a copy of EWoF prior to connection.")
            notices = check(page.replace("</html>", paperwork + "</html>"), 0, key)["meta"]["conditions"]
            assert paperwork in " ".join(notices)
            check(page.replace("$50.00", "TBC"), 6, key)
            check(page.replace("{end row}", "{end row}$90", 1), 6, key)
        assert check(duplicate, 0, key)["meta"]["skipped_count"] == 2
        for old, new in odd:
            partial = check(page.replace(old, new, 1), 0, key)
            detail = partial["meta"]
            assert detail["partial"] and detail["skipped_count"] == 1
            assert detail["listed"] == meta["listed"] == detail["total"] + 1
            assert detail["skipped"][0]["label"] and detail["skipped"][0]["position"] > 0
            assert partial["results"][-1] == data["results"][-1]
        with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()) as out:
            assert cli.main([key]) == 0
        assert "Skipped rates 1" in out.getvalue() and "complete page" not in out.getvalue()
        for old, new in edits + [("2020", "2999"), ("GST", "")]:
            assert old in page
            check(page.replace(old, new, 1), 6, key)
        for bad in ("", page[:-10], page + page, page.replace("</html>", '<a rel="next">Next</a></html>')):
            check(bad, 6, key)
    check(cli.nzfetch.Blocked("403"), 4, "gulf")
    check(cli.nzfetch.FetchError("timeout"), 5, "bayswater")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "gulf")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    import nztime
    assert cli.NZ is nztime.NZ
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["stays","lengths","prices","outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
