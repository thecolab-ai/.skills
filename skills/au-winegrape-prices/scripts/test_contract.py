#!/usr/bin/env python3
"""Offline vintage and workbook checks using synthetic purchases."""
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli
from smoke_test import SAMPLE
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = SAMPLE["index"].replace("2019", "2025")
ARGS = ["example valley", "SHIRAZ"]


def fixture(change=None):
    rows = [SAMPLE[k].copy() for k in ("header", "unreliable", "zero", "band")]
    if change:
        change(rows)
    strings, data = [], []
    for n, values in enumerate(rows, 1):
        data.append(f'<row r="{n}">')
        for col, value in zip("ABCDEFGH", values):
            kind = "n"
            if isinstance(value, str):
                kind = "s"
                strings.append(value)
                value = len(strings)-1
            data.append(f'<c r="{col}{n}" t="{kind}"><v>{value}</v></c>')
        data.append("</row>")
    columns = "".join(f'<tableColumn name="{name}"/>' for name in SAMPLE["header"])
    ref = f"A1:H{len(rows)}"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns:r="rels"><sheets><sheet name="Data" r:id="a"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" Target="worksheets/sheet8.xml"/></Relationships>')
        z.writestr("xl/tables/table1.xml", f'<table ref="{ref}"><tableColumns>{columns}</tableColumns></table>')
        z.writestr("xl/worksheets/sheet8.xml", f'<worksheet><dimension ref="{ref}"/><sheetData>' +
                   "".join(data) + "</sheetData></worksheet>")
        z.writestr("xl/sharedStrings.xml", "<sst>" +
                   "".join("<si><t>" + escape(s) + "</t></si>" for s in strings) + "</sst>")
    return buf.getvalue()


def checks():
    blob = fixture()
    link, _ = cli.latest(PAGE, datetime(2026, 12, 23).date())
    final = link.split("?")[0].lower() + "?language=en-AU"
    with patch.object(cli, "fetch_text", return_value=PAGE) as page, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(blob, "", final)) as file, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        out = cli.lookup(ARGS)
        zero, band = out["results"]
        assert zero["average_aud_per_tonne"] == 0 and band["purchase_value_aud"] == 1300
        assert out["meta"]["total"] == 3 and not out["meta"]["partial"]
        old = cli.lookup(ARGS + ["--vintage", "2025"])
        assert old["meta"]["partial"] and old["meta"]["historical"]
        assert old["results"][0]["unreliable"] and old["results"][0]["purchase_value_aud"] is None
        assert "Historical vintage 2025" in old["meta"]["note"]
        for label, alias in (("Pinot Gris/Grigio", "Pinot Gris"), ("Pinot Gris/Grigio", "Pinot Grigio"),
                             ("Mataro/Mourvedre", "Mourvèdre"), ("Durif/Petite Sirah", "Petite Sirah")):
            def grouped(table):
                for row in table[2:]:
                    row[1], row[3] = row[2] + " " + label, label
            file.return_value = (fixture(grouped), "", final)
            doc = cli.lookup(["Example Valley", alias])
            assert len(doc["results"]) == 2 and all(r["variety"] == label for r in doc["results"])
            assert "Combined category " + label in doc["meta"]["note"]
            assert cli.lookup(["Example Valley", alias, "--vintage", "2025"])["error"]["code"] == 2
            assert cli.lookup(["Example Valley", "Pinot"])["error"]["code"] == 2

        def damaged_exact(table):
            table[2][1], table[2][3] = "Example Valley Durif/Petite Sirah", "Durif/Petite Sirah"
            table[3][1], table[3][3], table[3][5] = "Example Valley Durif", "Durif", 0

        file.return_value = (fixture(damaged_exact), "", final)
        assert cli.lookup(["Example Valley", "Durif"])["error"]["code"] == 6
        assert cli.lookup(["Example Valley", "Petite Sirah"])["results"][0]["row"] == 3
        file.return_value = (blob, "", final)
        for bad in [[" ", "shiraz"], ["other", "shiraz"], ["Example Valley", "other"],
                    ARGS + ["--vintage", "2024"], ARGS + ["--vintage", "26"]]:
            assert cli.lookup(bad)["error"]["code"] == 2
        clock.now.return_value = datetime(2028, 1, 1)
        assert cli.lookup(ARGS)["meta"]["stale"]
        page.return_value = PAGE + '<link rel="alternate next" href="/more">'
        assert cli.lookup(ARGS)["error"]["code"] == 6
        for bad in [PAGE[:-8], PAGE * 2, PAGE.replace("2026", "2030"), PAGE + '<a rel="next">',
                    PAGE.replace("</html>", '<a href="?page=2">2</a></html>'),
                    PAGE.replace("2025-2026.xlsx", "2025-2027.xlsx")]:
            page.return_value = bad
            assert cli.lookup(ARGS)["error"]["code"] == 6
        page.return_value = PAGE
        file.return_value = (blob, "", final.replace("2026.xlsx", "2024.xlsx"))
        assert cli.lookup(ARGS)["error"]["code"] == 6
        for bad in [b"", blob[:-40], fixture(lambda t: t[0].reverse()), fixture(lambda t: t.pop(1))]:
            file.return_value = (bad, "", final)
            assert cli.lookup(ARGS)["error"]["code"] == 6
        for col, bad in [(0, 2016), (1, "wrong"), (4, "17: $300 - <$350"), (5, 0), (6, 2), (7, "na")]:
            file.return_value = (fixture(lambda t: t[3].__setitem__(col, bad)), "", final)
            doc = cli.lookup(ARGS)
            assert doc["results"] == [zero] and doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        file.return_value = (fixture(lambda t: t.append(t[3])), "", final)
        duplicate = cli.lookup(ARGS)["meta"]
        assert duplicate["skipped_count"] == 2
        assert [r["combination"] for r in duplicate["skipped"]] == ["Example Valley Shiraz"] * 2
        for exc, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="20"), 4)]:
            file.side_effect = exc
            error = cli.lookup(ARGS)["error"]
            assert error["code"] == code
            if exc.retry_after:
                assert error["retry_after"] == "20"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_grouped_names():
    exact = {"variety": "Durif"}
    groups = [{"variety": "Durif/Petite Sirah"}, {"variety": "Durif/Other"}]
    assert cli.select_variety([exact, *groups], "durif") == [exact]
    try:
        cli.select_variety(groups, "durif")
    except cli.Invalid:
        pass
    else:
        raise AssertionError("Ambiguous groups merged")


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url + "/")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.URL + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    checks()
    check_grouped_names()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
