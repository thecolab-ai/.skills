#!/usr/bin/env python3
"""Check the real Blacktown cells with a compact workbook wrapper."""
import io
import json
import zipfile
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 23)


def workbook(sample, extra=""):
    blob = io.BytesIO()
    strings, cells = [], []
    for address, value in sample.items():
        if address[0] in "OPYZ" and int(address[1:]) >= 8 and value != "nc":
            cells.append(f'<c r="{address}"><v>{value}</v></c>')
        else:
            cells.append(f'<c r="{address}" t="s"><v>{len(strings)}</v></c>')
            strings.append(f'<si><t>{escape(value)}</t></si>')
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Summary of offences"/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", '<sheet><c r="A3" t="str"><v>Title</v></c>'
                         + "".join(cells) + extra + "</sheet>")
    return blob.getvalue()


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    page = "".join(f'<a href="/content/dam/dcj/bocsar/documents/publications/lga/{name.replace(" ", "")}.xlsx">'
                   f'{name}</a> (XLSX, 50 KB)' for name in
                   ("New South Wales", "Greater Sydney", "Regional New South Wales", "Blacktown", "New South Wales"))
    page += 'Last updated: <time datetime="2026-12-14">'
    assert len(cli.directory(page, TODAY, [])[0]) == 4

    def parse(data, today=TODAY):
        return cli.summary(cli.cells(workbook(data)), "Blacktown", today, [])[0]

    rows = parse(sample)
    assert len(rows) == 13 and rows[0]["unit"] == "recorded victims"
    assert rows[1]["latest"] == {"count": 2700, "rate_per_100000": 615.3}
    assert rows[5]["previous"]["count"] == 156 and rows[5]["latest"]["count"] == 171
    assert parse(dict(sample, P8="0", Z8="nc"))[0]["latest"] == {"count": 0, "rate_per_100000": None}
    for change in (dict(P7="bad"), dict(A5="Sydney"), dict(Q6="Rank"), dict(B8="Murder")):
        try:
            parse(dict(sample, **change))
        except ValueError:
            continue
        raise AssertionError(change)
    assert parse(sample, date(2027, 5, 1))
    assert cli.directory(page, date(2027, 7, 1), [])
    for check in (lambda: cli.cells(b"missing"),
                  lambda: cli.directory(page.replace("XLSX,", ""), TODAY, [])):
        try:
            check()
        except (ValueError, zipfile.BadZipFile):
            continue
        raise AssertionError("Expected malformed or stale source failure")
    damaged = page.replace("Blacktown.xlsx", "broken")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged.encode(), "", cli.INDEX)):
        data = cli.lookup(["areas"])
        assert data["meta"]["skipped"] == ["Blacktown"] and len(data["results"]) == 3
        assert cli.lookup(["major", "Blacktown"])["error"]["code"] == 6
    target = "https://bocsar.nsw.gov.au/documents/publications/lga/Blacktown.xlsx"

    def reply(url, **kw):
        if url == cli.INDEX:
            return page.encode(), "text/html", url
        return workbook(sample), "", target

    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.lookup(["major", "Blacktown", "--offence", "assault"])["meta"]["returned"] == 3
        for args in (["major", "Greater Sydney LGA"], ["major", "unknown"], ["major", "Blacktown", "--offence", "missing"], ["areas", "--page", "2"]):
            assert cli.lookup(args)["error"]["code"] == 2
        assert cli.lookup(["major", "Blācktown LGA"])["meta"]["area"] == "Blacktown"
        sample = {k: v.strip() for k, v in sample.items()}
        # Either label could be the damaged one. Never keep the first by default.
        for change in (dict(B9=sample["B10"]), dict(B10=sample["B9"])):
            with patch.object(cli, "cells", return_value=sample | change):
                data = cli.lookup(["major", "Blacktown"])
                assert data["meta"]["skipped_count"] == 2 and data["meta"]["returned"] == 11
                assert cli.lookup(["major", "Blacktown", "--offence", "violence"])["error"]["code"] == 6
        for change in (dict(P20=""), dict(Z9="NaN"), dict(P10=None)):
            bad = {k: v for k, v in (sample | change).items() if v is not None}
            with patch.object(cli, "cells", return_value=bad):
                data = cli.lookup(["major", "Blacktown"])
                m = data["meta"]
                assert m["partial"] and m["skipped_count"] == 1 and "row " in m["skipped"][0]
                assert m["total"] == 13 and m["returned"] == 12
                assert cli.lookup(["major", "Blacktown", "--offence", "unknown"])["error"]["code"] == 6
        for broken in ('<c r="P9"><v>5</v></c>', '<c r="P9" t="e"><v>#REF!</v></c>',
                       '<c r="P9" t="s"><v>99999</v></c>'):
            modified = workbook({k: v for k, v in sample.items() if k != "P9" or " t=" not in broken}, broken)
            skipped = []
            valid, _ = cli.summary(cli.cells(modified), "Blacktown", TODAY, skipped)
            assert len(valid) == 12 and skipped == ["row 9 (Domestic violence related assault)"]
        # Construct the extra block with synthetic counts and the source boundaries.
        extra = dict(sample, B23="Manslaughter^", A70="Transport regulatory offences",
                     A71="Other offences", B34="Steal from dwelling", A30="Coercive Control")
        for i in range(21, 71):
            for col in "OPYZ":
                extra[col + str(i)] = "4"
            extra.setdefault(f"A{i}", f"Group {i}")
            extra.setdefault(f"B{i}", f"Type {i}")
        with patch.object(cli, "cells", return_value=extra):
            data = cli.lookup(["offences", "Blacktown"])
            assert data["meta"]["returned"] == 63 and "Robbery" in data["meta"]["warning"]
            assert "unreliable" in data["meta"]["warning"]
            for col in "OPYZ":
                with patch.dict(extra, {col + "71": "0"}):
                    assert cli.lookup(["offences", "Blacktown"])["error"]["code"] == 6
            assert data["results"][15]["unit"] == "recorded victims"
            assert data["results"][22]["offence"] == "Coercive Control"
            assert cli.lookup(["offences", "Blacktown", "--offence", "steal from dwelling"])["results"] == [data["results"][26]]
            extra["A71"] = "new row"
            assert cli.lookup(["offences", "Blacktown"])["error"]["code"] == 6
        for alias, name in (("NSW", "New South Wales"), ("Regional NSW", "Regional New South Wales")):
            with patch.object(cli, "download", return_value=page.encode()), patch.object(
                    cli, "cells", return_value=sample | {"A5": name.replace("Regional New South Wales", "NSW Regional")}):
                assert cli.lookup(["major", alias])["meta"]["area"] == name
        clock.now.return_value = datetime(2027, 7, 1)
        warning = cli.lookup(["major", "Blacktown"])["meta"]["warning"]
        assert "125 days" in warning and "six months" in warning
        target = target.replace("Blacktown", "Albury")
        assert cli.lookup(["major", "Blacktown"])["error"]["code"] == 6
    for raw, final in [(page.encode(), "https://bocsar.nsw.gov.au/"), (b"", cli.INDEX)]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/html", final)):
            assert cli.lookup(["areas"])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="15"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.lookup(["areas", "--json"])
            assert result["error"]["code"] == code and not result["results"]


if __name__ == "__main__":
    assert not cli.age_warning(125)
    assert "The quarterly directory is over 125 days old" in cli.age_warning(126)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
