#!/usr/bin/env python3
"""Exercise missing cells, shifted groups, dates, filters and failures offline."""
from datetime import datetime
import io
from unittest.mock import patch
import zipfile

import cli
from smoke_test import ROOT, PAGE, RAW, fixtures
from contract_test import run_contract_test


def change(part, old, new, raw=RAW):
    modified = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src, zipfile.ZipFile(modified, "w") as out:
        for path in src.namelist():
            content = src.read(path)
            if path.endswith(part + ".xml"):
                assert old in content
                content = content.replace(old, new)
            out.writestr(path, content)
    return modified.getvalue()


def check(code, *args, page=PAGE, raw=RAW, now=datetime(2026, 12, 23)):
    def fetch(url, **kwargs):
        if url == cli.PAGE:
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", url
        return raw, "xlsx", url

    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.PAGE)
    if code:
        assert data["results"] == []
    else:
        assert meta["returned"] == len(data["results"])
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
    return data


def check_listing():
    for more in ("<a rel='next' href='?page=2'>More</a>", '<link rel=NEXT>', '<a rel="external Next">More</a>'):
        check(6, page=PAGE.replace("</html>", more + "</html>"))


def check_withdrawn():
    check(6, page=PAGE.replace("<a ", "<a hidden "))
    for start, end in (('<div style="display:none">', "</div>"), ("<del>", "</del>")):
        check(6, page=PAGE.replace("<a ", start + "<a ").replace("</a>", "</a>" + end))


def check_ambiguous():
    countries = (ROOT / "tests/fixtures/citizenship.xlsx").read_bytes()
    duplicate = change("sheet10", b'C7" t="s"><v>5<', b'C7" t="s"><v>4<', countries)
    check(6, "--citizenship", "China", raw=duplicate)


def check_special():
    for name in ("Total Region", "Unknown Region", "Extramural Region"):
        check(2, "--region", name)


def checks():
    check_listing()
    check_withdrawn()
    check_ambiguous()
    check_special()
    for step in (0, 1):
        responses = [(PAGE.encode(), "text/html", cli.PAGE),
                     (RAW, "xlsx", cli.PAGE + "/redirect")]
        if step == 0:
            responses[0] = (PAGE.encode(), "text/html", cli.PAGE + "/redirect")
        with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 27)), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses) as fetch:
            result = cli.lookup(["--json"])
        assert fetch.call_count == step + 1
        assert result.get("error", {}).get("code") == 6 and "redirect" in result["error"]["message"]
    assert "640 days" in check(0, now=datetime(2028, 1, 1))["meta"]["note"]
    fixtures()
    region = check(0, "--region", "Manawatū–Whanganui Region")
    assert region["results"][-1]["students"] == 2070
    countries = (ROOT / "tests/fixtures/citizenship.xlsx").read_bytes()
    china = ["--citizenship", "China"]
    data = check(0, *china, raw=countries)
    assert data["meta"]["returned"] == 8 and data["results"][3]["students"] == 12555
    assert data["results"] == check(0, "--citizenship", "China, The People’s Republic of", raw=countries)["results"]
    assert check(0, "--citizenship", "South Korea", "--year", "2024", raw=countries)["results"][2]["students"] == 1905
    assert check(0, "--citizenship", "USA", raw=countries)["results"][0]["students"] == 1980
    assert check(0, "--citizenship", "Vietnam", raw=countries)["results"][0]["students"] == 810
    assert check(0, *china, "--year", "2015", raw=countries)["results"][0]["students"] == 755
    for name in ("", "Unlisted"):
        check(2, "--citizenship", name, raw=countries)
    check(2, *china, "--region", "Auckland", raw=countries)
    check(2, *china, "--year", "2014", raw=countries)
    check(6, *china, raw=change("sheet10", b">2015<", b">2014<", countries))
    check(6, *china, raw=change("sharedStrings", b"All international students", b"Other", countries))
    partial = check(0, *china, raw=change("sheet10", b">12555<", b">s<", countries))
    assert partial["meta"]["returned"] == 7 and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0]["sector"].endswith("universities")
    missing = check(0, *china, raw=change("sheet10", b' r="B21"', b' r="A21"', countries))
    assert missing["meta"]["returned"] == 7 and missing["meta"]["skipped"][0]["row"] == 21
    unknown = change("sheet10", b' r="C21"', b' r="A21"', countries)
    check(6, "--citizenship", "Unlisted", raw=unknown)
    warning = check(0, *china, raw=change("sheet10", b">12555<", b">12554<", countries))
    assert warning["meta"]["partial"] and warning["meta"]["warnings"][0]["year"] == 2025
    full = check(0)
    assert full["meta"]["total"] == 209 and full["meta"]["paging_complete"] and not full["meta"]["partial"]
    assert full["results"][-1]["students"] == 82910
    assert check(0, "--region", "unknown")["results"][-1]["students"] == 4220
    assert check(0, "--region", "extramural")["results"][-1]["students"] == 205
    old = check(0, "--year", "2024", "--region", "Otago Region")
    assert old["meta"]["latest_data"] == "2025" and old["results"][-1]["students"] == 3135
    for name in ("", "Auck", "Missing"):
        check(2, "--region", name)
    for year in ("2023", "2026", "0", "latest"):
        check(2, "--year", year)
    check(2, "--page", "2")
    for p in ("", PAGE[:-10], PAGE.replace("2025", "2023"), PAGE.replace("2026", "2027"),
              PAGE.replace(".xlsx", ".csv"), '<a rel="next">' + PAGE):
        check(6, page=p)
    check(6, raw=RAW[:-30])
    check(6, raw=b"")
    check(6, raw=change("sharedStrings", b"Provider Type", b"Currency"))
    check(6, raw=change("sharedStrings", b"2024-2025", b"2024-2026"))
    check(6, raw=change("sheet9", b' r="G26"', b' r="F26"'))
    for val in (b"", b"N/A", b"-1"):
        data = check(0, "--region", "Auckland", raw=change("sheet9", b">48490<", b">" + val + b"<"))
        assert data["meta"]["partial"] and data["meta"]["returned"] == 10
        assert data["meta"]["skipped"][0]["provider_type"] == "Total across all sectors"
    warning = check(0, raw=change("sheet9", b">48490<", b">48491<"))["meta"]
    assert warning["partial"] and warning["warnings"][0]["region"] == "Auckland Region"
    for broken in (change("sharedStrings", b"Polytechnics", b"Other"),
                   change("sheet9", b'<row r="14"', b'<row hidden="1" r="14"')):
        assert check(0, raw=broken)["meta"]["skipped_count"] == 19
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    checks()
    raise SystemExit(run_contract_test(ROOT))
