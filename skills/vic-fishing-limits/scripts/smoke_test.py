#!/usr/bin/env python3
"""Check VFA profile layout and live profile retrieval."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    body = SAMPLE["profile"].split("</h1>")[1].split("</main>")[0]
    row = cli.profile("Murray cod", body, cli.URL)
    assert row["fields"][2]["text"] == "Minimum: 55cm\nMaximum: 75cm"
    assert row["fields"][0]["text"] == "Murray cod"


def main():
    check_fixture()
    print("[PASS] fixture size wording")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["marine", "Snapper", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert data["meta"]["profiles_listed"] >= 40
    row, = data["results"]
    assert row["title"] == "Snapper" and any("Bag limit" in f["label"] for f in row["fields"])
    print("[PASS] live VFA marine profile")


if __name__ == "__main__":
    main()
