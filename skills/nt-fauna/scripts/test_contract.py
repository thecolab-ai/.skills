#!/usr/bin/env python3
"""Offline checks for the NT fauna workbook lookup."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import audit_skill
from smoke_test import fixture, workbook


def check(code, *args, raw=None, error=None):
    with patch.object(cli, "download", return_value=workbook() if raw is None else raw, side_effect=error), \
            patch.object(cli, "datetime") as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_catalogue():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/catalogue.html").read_bytes()
    link = "https://ftp-dlrm.nt.gov.au/main.html?download&weblink=" + "a"*32 + "&realfilename=NT_Species_List_Fauna.xlsx"
    path, params = link.split("?")
    reordered = path + "?" + "&".join(reversed(params.split("&")))
    paginated = page.replace(b"</html>", b"<a rel = 'next'>Next</a></html>")
    for body, suffix, target, code in ((page, "/", reordered, 0), (paginated, "", link, 6), (page, "", path, 6),
                                      (page, "/other", link, 6), (b"", "", link, 6), (page[:-10], "", link, 6)):
        replies = [(body, "text/html", cli.SOURCE + suffix), (workbook(), "", target)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    fixture()
    check_catalogue()
    assert check(0, "--group", "‘Frōgs’")["results"][0]["territory_description"] == "Introduced species"
    assert check(0, "--name", "Gouldian")["results"][0]["territory_description"] == "Vulnerable"
    # The original lookup could read all animal sheets without the optional key.
    no_key = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(workbook())) as source, zipfile.ZipFile(no_key, "w") as target:
        for part in source.namelist():
            if part != "xl/worksheets/sheet7.xml":
                target.writestr(part, source.read(part))
    partial = check(0, "--name", "Gouldian", raw=no_key.getvalue())
    row, = partial["results"]
    assert (row["territory_code"], row["epbc_code"], row["territory_description"]) == ("VU", "EN", None)
    assert not partial["meta"]["complete"] and "classification" in partial["meta"]["notice"]
    extinct = workbook(lambda s: s["3"][3].update(H="EN-EXNT"))
    assert check(0, "--code", "‘EN–EXNT’", raw=extinct)["results"][0]["territory_code"] == "EN-EXNT"
    check(2, "--group", "mammals", "--code", "EN", raw=extinct)
    bad = workbook(lambda s: s["2"][3].update(AA="odd cell"))
    good = check(0, "--group", "birds", raw=bad)
    assert [r["sheet_row"] for r in good["results"]] == [7]
    assert good["meta"]["skipped_count"] == 1 and good["meta"]["skipped"] == ["invalid birds row 6"]
    gap = workbook(lambda s: s["2"].__setitem__(3, None))
    after_gap = check(0, "--group", "birds", raw=gap)
    assert after_gap["results"][0]["sheet_row"] == 7 and "missing birds" in after_gap["meta"]["skipped"][0]
    check(6, "--group", "birds", "--page", "2", raw=bad)
    with patch.object(cli, "download", return_value=workbook()), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--group", "birds"]) == 0
    assert out.getvalue().count("Territory VU | Vulnerable") == 1

    def clear(sheets):
        for sheet in sheets.values():
            del sheet[3:]

    check(6, raw=workbook(clear))
    mixed = workbook(lambda s: s["5"].__delitem__(slice(3, None)))
    partial = check(0, raw=mixed)
    assert partial["results"] and not partial["meta"]["complete"]
    assert "fish" in partial["meta"]["notice"]
    assert check(0, "--group", "birds", raw=mixed)["results"]
    check(6, "--name", "missing", raw=mixed)
    check(6, "--group", "fish", raw=mixed)
    check(6, "--name", "absent", raw=workbook(lambda s: s["5"][3].pop("H")))
    row, = check(0, "--group", "Reptiles", "--code", "cr")["results"]
    assert row["species"] == "Dermochelys coriacea" and row["epbc_code"] == "EN"
    row, = check(0, "--name", "smithii smithii")["results"]
    assert row["common_name"] == "Partridge Pigeon (eastern)"
    sparse = workbook(lambda s: s["5"][3].pop("G"))
    assert check(0, "--name", "Lates", raw=sparse)["results"][0]["common_name"] is None
    with patch.object(cli, "PAGE", 1):
        assert check(0, "--group", "birds")["meta"]["next_page"] == 2
        end = check(0, "--group", "birds", "--page", "2")["meta"]
        assert end["paging_complete"] and not end["complete"]
        check(2, "--group", "birds", "--page", "3")
    for option in ("--code", "--name", "--group", "--page"):
        check(2, option, "absent")
    for change in (lambda s: s["2"][1].update(B="45670"), lambda s: s["4"][2].update(H="OTHER"),):
        check(6, raw=workbook(change))
    for change, detail in ((lambda s: s["5"][3].pop("H"), "fish row 6"),
                           (lambda s: s["2"].append(s["2"][-1]), "duplicate birds")):
        meta = check(0, raw=workbook(change))["meta"]
        assert not meta["complete"] and detail in meta["notice"]
    old = workbook(lambda s: [v[1].update(B="30000") for v in s.values()])
    assert "730 days" in check(0, raw=old)["meta"]["notice"]
    check(6, raw=workbook()[:-40])
    check(4, error=cli.nzfetch.Blocked("403"))
    limited = check(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    check(5, error=cli.nzfetch.FetchError("timeout"))
    print("[PASS] filters, paging, missing cells, dates, duplicate taxa and outages")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
