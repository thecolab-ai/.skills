#!/usr/bin/env python3
"""Check location alignment and unpublished rates offline."""
from datetime import date
import io
import json
import zipfile
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
UPDATED = date(2026, 10, 7)
TODAY = date(2026, 12, 23)


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    published, rows = cli.extract(sample, UPDATED, 2025, TODAY)
    assert published == "2026-10-09" and len(rows) == 10
    assert rows[2025][-1]["worker_deaths"] == 222 and rows[2025][-1]["rate_per_100000_workers"] == 1.5
    for year in (2019, 2025):
        act = rows[year][-2]
        assert act["worker_deaths"] == 0 and act["rate_marker"] == "NP" and act["rate_per_100000_workers"] is None
    rates = sample["Table 7.2"]
    for column in "A" + cli.COLUMNS:
        a, b = column + "8", column + "14"
        rates[a], rates[b] = rates[b], rates[a]
    assert cli.extract(sample, UPDATED, 2025, TODAY)[1] == rows
    counts = sample["Table 7.1"]
    for change in ({"A1": "financial"}, {"A9": "Victoria?", "A10": "Other?"}, {"K7": "2024"},
                   {"K8": "0"}, {"A17": "other"}, {"AA8": "extra"}):
        try:
            cli.extract({**sample, "Table 7.1": counts | change}, UPDATED, 2025, TODAY)
        except ValueError:
            continue
        raise AssertionError("Broken table accepted")
    for day in (date(2026, 10, 8),):
        try:
            cli.extract(sample, UPDATED, 2025, day)
        except ValueError:
            continue
        raise AssertionError("Wrong release date accepted")
    page = ('<html><table><tr><td>Data last updated</td><td>7 October 2026</td></tr>'
            '<tr><td>Temporal coverage</td><td>January 2003 - December 2025</td></tr></table>'
            '<a href="/sites/default/files/2026-10/traumatic_injury_fatalities_detailed_data_file.xlsx">Data</a></html>')
    for bad in (page.replace("</html>", '<link rel="alternate next" href="/more"></html>'),
                page.replace("</html>", '<a href="?page=2">2</a></html>'), page.replace("</html>", "")):
        with patch.object(cli, "fetch_text", return_value=bad), patch.object(cli.nzfetch, "fetch_bytes") as fetch:
            assert cli.lookup([])["error"]["code"] == 6
            fetch.assert_not_called()
    check_locations(page, sample)
    link = cli.release(page)[0]
    with patch.object(cli, "fetch_text", return_value=page):
        for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                          (cli.nzfetch.RateLimited("429", retry_after="15"), 4), ((b"invalid", "", link), 6),
                          ((b"", "", link), 6), ((b"data", "", cli.URL), 6)):
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[exc]):
                assert cli.lookup([])["error"]["code"] == code
        for argv in (["--year", "2015"], ["--state", "unknown"], ["--page", "2"]):
            assert cli.lookup(argv)["error"]["code"] == 2
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"sample", "", link)), \
                patch.object(cli, "sheets", return_value=sample), patch.object(cli, "extract", return_value=(published, rows)):
            with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
                clock.now.return_value = cli.datetime(2028, 10, 7)
                assert "over 550 days" in cli.lookup([])["meta"]["warning"]
            data = cli.lookup(["--state", "act", "--year", "2019"])
            assert data["meta"]["partial"] and data["results"] == [rows[2019][-2]]


def check_locations(page, sample):
    financial = {"Cover page": sample["Cover page"]}
    for number in (1, 2):
        table = sample[f"Table 7.{number}"].copy()
        table["A1"] = table["A1"].replace(f"7.{number}.", f"7.{number + 2}.").replace(
            "(calendar) to 2025", "(financial) to 2024-25")
        for i, col in enumerate(cli.COLUMNS):
            table[col + "7"] = f"{2015 + i}-{16 + i}"
        financial[f"Table 7.{number + 2}"] = table
    financial["Table 7.3"].update(K12="38", K16="232")
    # Exercise the actual sheet selection and an Excel error in a single rate.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        sheets, rels = [], []
        for i, (name, table) in enumerate(financial.items()):
            sheets.append(f'<sheet name="{name}" r:id="r{i}"/>')
            rels.append(f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>')
            cells = []
            for ref, value in table.items():
                kind = "str"
                if name == "Table 7.4" and ref == "K12":
                    kind, value = "e", "#N/A"
                cells.append(f'<c r="{ref}" t="{kind}"><v>{value}</v></c>')
            z.writestr(f"xl/worksheets/sheet{i}.xml", "<sheet>" + "".join(cells) + "</sheet>")
        z.writestr("xl/workbook.xml", '<book xmlns:r="rels"><workbookPr/>' + "".join(sheets) + "</book>")
        z.writestr("xl/_rels/workbook.xml.rels", "<rels>" + "".join(rels) + "</rels>")
        z.writestr("xl/sharedStrings.xml", "<sst/>")
    with patch.object(cli, "fetch_text", return_value=page), patch.object(cli, "fetch_file", return_value=buf.getvalue()), \
            patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 23)
        data = cli.lookup(["--state", "Western Australia", "--financial-year", "2024–25"])
        assert len(data["results"]) == 1, data
        row, = data["results"]
        assert row["year"] == data["meta"]["latest_data"] == "2024-25"
        assert data["meta"]["period"] == "financial" and row["worker_deaths"] == 38
        assert data["meta"]["partial"] and row["rate_marker"] == "#N/A" and row["rate_per_100000_workers"] is None
        assert cli.lookup(["--financial-year", "2024-26"])["error"]["code"] == 2
        assert cli.lookup(["--financial-year", "2024-25", "--year", "2025"])["error"]["code"] == 2
        with patch.object(cli, "sheets", return_value=sample):
            for name, code in (("“Nēw South–Wales”", "NSW"), ("Northern Territory", "NT"), ("Australia", "AU")):
                assert cli.lookup(["--state", name])["results"][0]["state"] == code
            assert cli.lookup(["--financial-year", "2024-25"])["error"]["code"] == 6
            with patch.dict(sample["Table 7.2"], {"A9": "Victoria?"}):
                assert cli.lookup(["--state", "AU"])["results"][0]["worker_deaths"] == 222
                with patch.dict(sample["Table 7.1"], {"K16": "223"}):
                    assert cli.lookup(["--state", "AU"])["error"]["code"] == 6
            with patch.dict(sample["Table 7.1"], {"A9": "Victoria?"}):
                data = cli.lookup([])
                assert len(data["results"]) == 8 and data["meta"]["partial"]
                assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["state"] == "VIC"
                assert cli.lookup(["--state", "VIC"])["error"]["code"] == 6
                assert cli.lookup(["--state", "NSW"])["results"][0]["worker_deaths"] == 77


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
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
