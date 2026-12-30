#!/usr/bin/env python3
"""Offline housing workbook tests."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, LABEL, check_fixture, workbook

PAGE = "<html>" + "".join(f'<a href="/content/dam/dcj/dcj-website/documents/{k}.xlsx">{cli.LABELS[k]} {v}</a>' for k, v in LABEL.items()) + "</html>"


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(mode, *args, page=PAGE, body=None, expected=0, catalogue=cli.PAGE, final=None):
    if body is None:
        body = workbook(SAMPLE.get(mode, []))
    url = f"https://{cli.HOST}/content/dam/dcj/dcj-website/documents/{mode}.xlsx"
    replies = [page if isinstance(page, Exception) else (page.encode(), "", catalogue), (body, "", final or url)]
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([mode, *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    invoke("zones", page=PAGE + "<a rel = 'NeXt' href='?page=2'>Next</a>", expected=6)
    invoke("zones", catalogue=f"https://{cli.HOST}/", expected=6)
    invoke("zones", final=f"https://{cli.HOST}/documents/medians.xlsx", expected=6)
    z = invoke("zones", "--match", "nn7", final=f"https://{cli.HOST}/documents/zones.xlsx")
    assert z["meta"]["total"] == 5 and z["meta"]["paging_complete"]
    assert z["results"][0]["total"] == 2461 and z["meta"]["units"] == "households"
    m = invoke("medians", "--match", "Western")
    assert m["results"][0]["priority"] == 4.7 and m["results"][0]["general"] == 23.7
    assert m["meta"]["units"] == "months" and m["meta"]["as_at"] == "2026-09-30"
    for query in ("", "unknown", " "):
        invoke("zones", "--match", query, expected=2)
    invoke("missing", expected=2)
    for page in ("", PAGE + PAGE, PAGE.replace("November", "October")):
        invoke("zones", page=page, expected=6)
    assert invoke("zones", "--match", "‘NN–7’")["results"] == z["results"]
    assert invoke("medians", "--match", "‘Sōuthern & Western’")["results"] == m["results"]
    rows = deepcopy(SAMPLE["zones"])
    rows[2]["B"] = "One/Two"
    assert invoke("zones", "--match", "One–Two", body=workbook(rows))["results"][0]["code"] == "NN10"
    rows[3]["B"] = "Two Rivers"
    for term in ("/", "/Two", "One / Two"):
        assert [r["code"] for r in invoke("zones", "--match", term, body=workbook(rows))["results"]] == ["NN10"]
    # DCJ uses the same month-only label in both archive sections.
    for mode in ("zones", "medians"):
        links = "".join(f'<a href="/content/dam/dcj/{file}.xlsx">September 2025</a>'
                        for file in ("register-by-allocation-zone-as-at-30-sep-25",
                                     "median-waiting-time-by-district-sep-2025"))
        page = PAGE.replace("</html>", links + "</html>")
        rows = json.loads(json.dumps(SAMPLE[mode]).replace("November", "September").replace("2026", "2025"))
        if mode == "zones":
            rows[2]["E"] = "<5"
            del rows[2]["D"]
            rows[3] = {"A": "NN14", "B": "Denman"}
        file = "register-by-allocation-zone-as-at-30-sep-25" if mode == "zones" else "median-waiting-time-by-district-sep-2025"
        url = f"https://dcj.nsw.gov.au/content/dam/dcj/{file}.xlsx"
        data = invoke(mode, "--period", "2025-09", page=page, body=workbook(rows), final=url)
        assert data["meta"]["as_at"] == "2025-09-30" and data["meta"]["paging_complete"]
        if mode == "zones":
            assert data["results"][0]["total"] == "<5" and data["results"][1]["total"] is None
        invoke(mode, "--period", "2025-09", page=page.replace(links, links*2), final=url, expected=6)
    # Missing the same district in both sections cannot look complete.
    rows = deepcopy(SAMPLE["medians"])
    rows[2] = rows[6] = {}
    invoke("medians", body=workbook(rows), expected=6)
    invoke("zones", page=PAGE[:-7], expected=6)
    invoke("zones", "--period", "2026-13", expected=2)
    for mode, date in (("zones", "November"), ("medians", "September")):
        rows = json.loads(json.dumps(SAMPLE[mode]).replace("30 " + date, "15 " + date))
        page = PAGE.replace("30 " + date, "15 " + date)
        invoke(mode, page=page, body=workbook(rows), expected=6)
    rows = json.loads(json.dumps(SAMPLE["medians"]).replace("September", "November"))
    invoke("medians", page=PAGE.replace("September", "November"), body=workbook(rows), expected=6)
    invoke("zones", "--period", "2026-10", expected=6)
    assert invoke("zones", "--period", "2026-11")["meta"]["as_at"] == "2026-11-30"
    for mode, date, old, new in (("zones", "2026-10", "30 November", "31 October"),
                                  ("medians", "2026-06", "September", "June")):
        link = f'<a href="/content/dam/dcj/previous.xlsx">{new} 2026</a>'
        page = PAGE.replace("</html>", link + "</html>")
        rows = json.loads(json.dumps(SAMPLE[mode]).replace(old, new))
        if mode == "medians":
            rows[2]["B"] = "4.6817248459958929"
        url = "https://dcj.nsw.gov.au/content/dam/dcj/previous.xlsx"
        data = invoke(mode, "--period", date, page=page, body=workbook(rows), final=url)
        assert data["meta"]["as_at"].startswith(date) and data["meta"]["source_url"] == url
        if mode == "medians":
            assert data["results"][0]["priority"] == 4.7
        invoke(mode, "--period", date, page=page, final=url, expected=6)
        invoke(mode, "--period", date, page=page.replace(link, link*2), expected=6)
    for mode, index, col, value in (("zones", 1, "C", "General"), ("medians", 1, "B", "as at 31 July")):
        rows = deepcopy(SAMPLE[mode])
        rows[index][col] = value
        invoke(mode, body=workbook(rows), expected=6)
    for mode, index, col, value, name in (("zones", 2, "E", "25", "Tea Gardens"),
                                         ("zones", 3, "A", "NN7", "Newcastle"),
                                         ("zones", 4, "D", "x", "Newcastle"),
                                         ("medians", 2, "A", "Other", "Northern District"),
                                         ("medians", 8, "B", "n/a", "NSW")):
        rows = deepcopy(SAMPLE[mode])
        rows[index][col] = value
        data = invoke(mode, body=workbook(rows))
        assert data["results"] and not data["meta"]["paging_complete"]
        assert data["meta"]["skipped"] == len(data["meta"]["skipped_records"])
        assert name in data["meta"]["notice"]
        invoke(mode, "--match", name, body=workbook(rows), expected=6)
        if value == "NN7":
            assert data["meta"]["skipped"] == 2
            invoke(mode, "--match", "NN7", body=workbook(rows), expected=6)
    for rows in ([], SAMPLE["zones"][:-1], SAMPLE["zones"][:2] + SAMPLE["zones"][-2:]):
        invoke("zones", body=workbook(rows), expected=6)
    invoke("zones", body=workbook(SAMPLE["zones"])[:-30], expected=6)
    for year, code in (("2024", 0), ("2027", 6)):
        rows = json.loads(json.dumps(SAMPLE["zones"]).replace("2026", year))
        data = invoke("zones", body=workbook(rows), page=PAGE.replace("2026", year), expected=code)
        if not code:
            assert data["meta"]["stale"]
    invoke("zones", page=cli.nzfetch.Blocked("403"), expected=4)
    invoke("zones", page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("medians", page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(report))


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    raise SystemExit(main())
