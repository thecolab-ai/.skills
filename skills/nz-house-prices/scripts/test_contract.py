#!/usr/bin/env python3
"""Repository contract plus offline checks against a trimmed real workbook."""
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))

import cli  # noqa: E402
import workbook  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

# Rows for six areas from the September 2026 workbook, captured 2026-12-22.
EXCERPT = (SKILL_DIR / "tests" / "fixtures" / "property-sales-september-2026-excerpt.xlsx").read_bytes()
LINK = "/assets/202612Pub-Property-and-Sales-data-download-September-2026.xlsx?m=752aeed"
PAGE = f'<a href="{LINK}" class="link__download">Property and sales statistics data download</a>'


class Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 22)


def edited(part, old, new):
    """The excerpt with one text change, to imitate a changed source."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(EXCERPT)) as source, zipfile.ZipFile(out, "w") as target:
        for name in source.namelist():
            body = source.read(name)
            if name == part:
                assert old in body, old
                body = body.replace(old, new)
            target.writestr(name, body)
    return out.getvalue()


def run(argv, body=EXCERPT, page=PAGE, error=None, today=Today, downloads=None, cache=None):
    def fetch_text(url, **_kw):
        if error:
            raise error
        return page

    def fetch_bytes(url, **_kw):
        if downloads is not None:
            downloads.append(url)
        return body, "application/octet-stream", url

    out, err = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_CACHE_HOME": cache or folder}), patch.object(
        workbook.nzfetch, "fetch_text", fetch_text
    ), patch.object(workbook.nzfetch, "fetch_bytes", fetch_bytes), patch.object(cli, "date", today), redirect_stdout(
        out
    ), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def price_checks():
    code, data = run(["price", "--area", "hamilton"])
    row = data["results"][0]
    assert code == 0 and len(data["results"]) == 1, data
    assert row["area"] == "Hamilton City" and row["median_sale_price_nzd"] == 742000 and row["sales_count"] == 2723, row
    assert (row["period_start"], row["period"], row["period_months"]) == ("2025-10", "2026-09", 12), row
    assert data["meta"]["latest_data"] == "2026-09" and "CC BY 4.0" in data["meta"]["licence"]

    code, data = run(["price", "--area", "Wellington"])
    assert [r["area_type"] for r in data["results"]] == ["Region", "Territorial Authority"], data["results"]
    assert "matches 2 areas" in data["meta"]["warnings"][0]
    code, data = run(["price", "--area", "Wellington", "--area-type", "council"])
    assert [r["area"] for r in data["results"]] == ["Wellington City"]
    code, data = run(["price", "--area", "Kapiti Coast"])
    assert code == 0 and data["results"][0]["area"] == "Kāpiti Coast District"
    print("[PASS] fixture medians, sales counts, period labels and area names")

    # The 3-month row for Chatham Islands has a count but no price cells, so a
    # reader that trusts cell order would shift values across columns.
    rows = [
        r for r in run(["price", "--area", "Chatham Islands", "--rolling", "12", "--from", "2025-08"])[1]["results"]
    ] + run(["price", "--area", "Chatham Islands", "--rolling", "3", "--from", "2025-08"])[1]["results"]
    assert rows and all(r["median_sale_price_nzd"] is None and r["sales_count"] < 50 for r in rows), rows
    print("[PASS] fixture suppressed prices are null, never zero or a shifted column")


def missing_sales_checks():
    """Regression: a row without a sales count crashed the text output."""
    row = dict.fromkeys(("median_sale_price_nzd", "lower_quartile_sale_price_nzd", "upper_quartile_sale_price_nzd"), 1)
    row.update(area="X", area_type="Region", period_description="sales agreed in May 2026")
    meta = {"warnings": [], "source_url": "u", "latest_data": "d", "retrieved_at": "r", "licence": "l"}
    for count, expected in ((None, "number of sales not published"), (0, "0 sales"), (1234, "1,234 sales")):
        out = io.StringIO()
        with redirect_stdout(out):
            cli.print_human("price", {"results": [{**row, "sales_count": count}], "meta": meta})
        assert expected in out.getvalue(), out.getvalue()


def index_checks():
    code, data = run(["index", "--area", "NZ"])
    row = data["results"][0]
    assert code == 0 and row["house_price_index"] == 1321, row
    # The workbook leaves this cell blank because the index fell from 1337.
    assert row["annual_change_percent"] == -1.2 and row["annual_change_basis"] == "calculated", row
    assert any("blank when prices fell" in w for w in data["meta"]["warnings"])
    assert "not dollars" in data["meta"]["figures"]["house_price_index"]
    assert cli.annual_change(0.041, 988, 949) == (4.1, "published")
    assert cli.annual_change(None, 988, None) == (None, None)
    try:
        cli.annual_change(4.1, 988, 949)
    except workbook.SourceChanged:
        pass
    else:
        raise AssertionError("a change of unit was accepted")
    print("[PASS] fixture annual falls are reported although the source leaves them blank")


def failure_checks():
    for argv, text in (
        (["price", "--area", "Atlantis"], "unknown area"),
        (["price", "--area", "Kapiti"], "Did you mean: Kāpiti Coast District"),
        (["price", "--area", "NZ", "--from", "2027-01"], "covers"),
        (["price", "--area", "NZ", "--from", "2026-09", "--to", "2026-08"], "must not be after"),
        (["price", "--area", "NZ", "--from", "2026-9"], "YYYY-MM"),
        (["index", "--area", "NZ", "--rolling", "12"], "invalid choice"),
        (["index", "--area", "Chatham Islands"], "unknown area"),
    ):
        code, data = run(argv)
        assert code == 2 and data["results"] == [] and text in data["error"]["message"], (argv, data)

    strings = "xl/sharedStrings.xml"
    for body, page, text in (
        (edited(strings, b">median_sale_price<", b">typical_price<"), PAGE, "no column(s) median_sale_price"),
        (edited("xl/workbook.xml", b'name="Sales"', b'name="Prices"'), PAGE, "no sheet named 'Sales'"),
        (edited(strings, b">12-Month rolling<", b">Year<"), PAGE, "no '12-Month rolling' rows"),
        (b"<html>maintenance</html>", PAGE, "did not return an Excel workbook"),
        (EXCERPT, "<html>moved</html>", "found 0"),
        (EXCERPT, PAGE + PAGE.replace("September", "October"), "found 2"),
    ):
        code, data = run(["price", "--area", "NZ"], body=body, page=page)
        assert code == 6 and data["results"] == [] and text in data["error"]["message"], (text, data)
    code, data = run(["price", "--area", "NZ"], error=workbook.nzfetch.Blocked("HTTP 403"))
    assert code == 4 and data["error"]["type"] == "blocked"
    code, data = run(["price", "--area", "NZ"], error=workbook.nzfetch.FetchError("timed out"))
    assert code == 5 and data["error"]["type"] == "upstream_unavailable"

    class Later(date):
        @classmethod
        def today(cls):
            return cls(2027, 8, 1)

    assert any(w.startswith("Stale") for w in run(["price", "--area", "NZ"], today=Later)[1]["meta"]["warnings"])
    assert any(w.startswith("Partial") for w in run(["price", "--area", "NZ", "--from", "1970-01"])[1]["meta"]["warnings"])
    print("[PASS] fixture unknown input, changed format, blocks and stale data are explicit")


def cache_checks():
    downloads = []
    with tempfile.TemporaryDirectory() as folder:
        first = run(["areas"], downloads=downloads, cache=folder)[1]
        again = run(["areas"], downloads=downloads, cache=folder)[1]
        assert len(downloads) == 1 and first["meta"]["retrieved_at"] == again["meta"]["retrieved_at"]
        run(["areas"], page=PAGE.replace("752aeed", "newtoken"), downloads=downloads, cache=folder)
        assert len(downloads) == 2 and len(list(Path(folder).rglob("*.xlsx"))) == 1
    assert {(r["area"], r["area_type"]) for r in first["results"]} >= {("New Zealand", "National"), ("Hamilton City", "Territorial Authority")}
    print("[PASS] fixture a new edition replaces the cached one")


def ownership_checks():
    """A refresh may remove only what this skill can prove it wrote. Works in a temporary directory only."""
    newer = PAGE.replace("752aeed", "newtoken")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "nz-house-prices"
        run(["areas"], cache=folder)
        [old] = root.iterdir()
        record = json.loads((old / "record.json").read_text())

        def edition(name, book=EXCERPT, **changes):
            path = root / name
            path.mkdir()
            (path / "workbook.xlsx").write_bytes(book)
            (path / "record.json").write_text(json.dumps({**record, "folder": name, **changes}))

        # Files that only look like ours: by extension, by the earlier cache naming, and by folder name.
        for name in ("my-notes.xlsx", "my-notes.json", "0123456789abcdef01234567.xlsx", "0123456789abcdef01234567.json", "edition-notes"):
            (root / name).write_text("mine")
        shutil.copytree(old, root / "edition-my-copy")
        edition("edition-edited", book=EXCERPT + b"my edit")
        edition("edition-extra", note="mine")
        edition("edition-other-writer", writer="me")
        edition("edition-list")
        (root / "edition-list" / "record.json").write_text("[]")
        (root / "edition-half").mkdir()
        (root / "edition-half" / "workbook.xlsx").write_bytes(EXCERPT)
        outside = Path(folder) / "elsewhere"
        shutil.copytree(old, outside)
        (outside / "record.json").write_text(json.dumps({**record, "folder": "edition-link"}))
        (root / "edition-link").symlink_to(outside, target_is_directory=True)
        kept = {path: path.read_bytes() for path in Path(folder).rglob("*") if path.is_file() and old not in path.parents}

        def unchanged():
            return all(path.is_file() and path.read_bytes() == body for path, body in kept.items())

        # A bad download, or a disk that cannot take the new edition, costs nothing: not even our own old copy.
        damaged = bytearray(EXCERPT)
        damaged[len(damaged) // 3] ^= 0xFF
        empty = io.BytesIO()
        zipfile.ZipFile(empty, "w").close()
        before = sorted(root.rglob("*"))
        for body in (b"<html>maintenance</html>", EXCERPT[: len(EXCERPT) // 2], bytes(damaged), empty.getvalue()):
            code, data = run(["areas"], body=body, page=newer, cache=folder)
            assert code == 6 and "did not return an Excel workbook" in data["error"]["message"], data
        # Nor does a real workbook the commands can no longer read, and it is not kept to fail again.
        renamed = edited("xl/workbook.xml", b'name="Sales"', b'name="Property Sales"')
        code, data = run(["areas"], body=renamed, page=newer, cache=folder)
        assert code == 6 and "no sheet named 'Sales'" in data["error"]["message"], data
        with patch.object(Path, "write_text", side_effect=OSError("disk full")):
            assert run(["areas"], page=newer, cache=folder)[0] == 5
        assert sorted(root.rglob("*")) == before and unchanged()

        # The good download removes the proven old edition, but not a note the user put inside it.
        (old / "note.txt").write_text("mine")
        assert run(["areas"], page=newer, cache=folder)[0] == 0
        assert unchanged() and [path.name for path in old.iterdir()] == ["note.txt"]
        ours = [path for path in root.glob("edition-*") if workbook._owned(path)]
        assert len(ours) == 1 and workbook._owned(ours[0])["url"].endswith("newtoken")
        # An edition someone changed is not used as a cache either.
        (ours[0] / "workbook.xlsx").write_bytes(EXCERPT + b"x")
        downloads = []
        assert run(["areas"], page=newer, downloads=downloads, cache=folder)[0] == 0 and len(downloads) == 1
    print("[PASS] fixture a refresh keeps every file the skill cannot prove it wrote")


if __name__ == "__main__":
    ownership_checks()
    missing_sales_checks()
    price_checks()
    index_checks()
    failure_checks()
    cache_checks()
    raise SystemExit(run_contract_test(SKILL_DIR))
