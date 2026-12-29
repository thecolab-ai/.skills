#!/usr/bin/env python3
"""Check a trimmed page then one published grand final."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    (first, last), skipped = cli.parse(SAMPLE, 2026)
    assert not skipped
    assert first["attendance"] == 40372 and first["teams"][0]["points"] == 132
    assert last["date"] == "2026-09-26" and last["tables_stage"] == "Grand Final"
    assert last["teams"][1]["goals"] == 14 and last["teams"][1]["behinds"] == 12


def main():
    check_fixture()
    print("[PASS] fixture full-time points and match dates")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["2025", "--date", "2025-09-27", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    row, = data["results"]
    assert row["tables_stage"] == "Grand Final" and row["venue"] == "M.C.G."
    assert [t["points"] for t in row["teams"]] == [75, 122]
    print("[PASS] live 2025 AFL grand final")


if __name__ == "__main__":
    main()
