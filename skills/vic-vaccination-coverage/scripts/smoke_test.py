#!/usr/bin/env python3
"""Check historical reporting boundaries and a live Victorian coverage row."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
    quarters, rows = cli.parse(page, date(2026, 12, 1))
    assert len(rows) == 18 and quarters[-1] == "March 2024"
    assert rows[0]["whole_population"] == "88.0%"
    assert rows[0]["aboriginal_and_torres_strait_islander_population"] == "55.2%"
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        assert len(cli.run([])["results"]) == 3
        assert cli.run(["--age", "5", "--vaccine", "mmr"])["error"]["code"] == 2
        assert cli.run(["--vaccine", "unknown"])["error"]["code"] == 2
    for old, new in (("Whole Population", "Subgroup"), ("DTP", "Polio"), ("88.0%", "101%"),
                     ("88.0%", ""), ("September", "June"), ("</html>", ""), ("<tr>", "<xx>"),
                     ("</main>", '<a rel="next"></a></main>'),
                     ("</main>", "<a class='next' href='/2'>&rarr;</a></main>"), ("24 months", "25 months")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace(old, new, 1)):
            assert cli.run([])["error"]["code"] == 6, old
    try:
        cli.parse(page, date(2023, 10, 1))
    except ValueError:
        pass
    else:
        raise AssertionError("Future assessment accepted")
    for error, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                        (cli.nzfetch.RateLimited("429", retry_after="60"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=error):
            assert cli.run([])["error"]["code"] == code


if __name__ == "__main__":
    check_fixtures()
    result = cli.run(["--age", "1", "--vaccine", "Hep B"])
    assert result["results"] and result["results"][0]["measure"] == "Hep B", result
    print("[PASS] live", result["meta"]["latest_data"], result["results"][0])
