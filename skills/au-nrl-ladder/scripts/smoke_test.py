#!/usr/bin/env python3
"""Check the trimmed numeric sample and one historical ladder."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    row = cli.club(SAMPLE["positions"][0], 1)
    assert row["points"] == 14 and row["wins"] == 7
    assert row["played"] == 9 and row["points_difference"] == 116


def main():
    check_fixture()
    print("[PASS] fixture wins and scoring")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["nrlw", "--season", "2024", "--round", "9", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0 and data["meta"]["clubs_listed"] == 10, data
    assert data["results"][0]["points_difference"] == 116
    print("[PASS] live 2024 NRLW table")


if __name__ == "__main__":
    main()
