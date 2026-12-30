#!/usr/bin/env python3
"""Offline repository and QAGOMA contracts."""
import json
import cli
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from smoke_test import card, run, patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    source = '<h2 class="heading-lg">Current & Upcoming</h2><ul>' + "".join(card(*r) for r in sample) + "</ul></section></html>"
    blank = source.replace("".join(card(*r) for r in sample), "")
    for page, final in ((blank, cli.URL), (source, cli.ROOT + "/")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
            assert run()[0] == 6

    class Clock(cli.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 2, 3)
    dated = source.replace("2026", "2024").replace("2027", "2025", 1)
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(dated.encode(), "text/html", cli.URL + "/")):
        code, data = run("--search", "Twó")
        assert not code and "Study One" in data["meta"]["warning"]
        assert data["meta"]["total"] == len(sample) and data["meta"]["returned"] == 1
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        def serve(page):
            fetch.return_value = (page.encode(), "text/html", cli.URL)

        serve(source.replace("Study Two", "Make, Believe, Magic").replace("Apr –", "Apr -"))
        code, data = run("--venue", "Gāllery—of Modern Art", "--search", "“make believe magic”")
        assert code == 0 and data["results"][0]["start_date"] == "2027-04-12"
        assert data["results"][0]["subtitle"] is None
        code, data = run("--venue", "Queensland Art Gallery", "--search", "Study: One")
        assert code == 0 and data["results"][0]["subtitle"] == "One"
        # A punctuation-only substring was a valid literal query before title folding.
        code, data = run("--search", ",")
        assert code == 0 and [r["title"] for r in data["results"]] == ["Make, Believe, Magic"]
        assert run("--search", ":")[0] == 2
        serve(source.replace("</ul></li>", "</ul>\n  </li>"))
        assert run()[0] == 0
        for link in ('<a rel="nofollow next" href="?p=2">More</a>', '<a href="?page=2">2</a>'):
            serve(source.replace("</html>", link + "</html>"))
            assert run()[0] == 6

        for old, new in (("2026", "2028"), ("2026 – 3 Feb 2027", "–"), ("Free", ""), ("card__where", "changed"),
                         ('href="/exhibition/sample-a"', 'href="/other"')):
            serve(source.replace(old, new, 1))
            code, data = run()
            assert code == 0 and [r["title"] for r in data["results"]] == ["Study Two", "Study Three"]
            meta = data["meta"]
            assert meta["total"] == 3 and meta["skipped_count"] == 1
            assert "Study One" in meta["skipped"][0] and "Study One" in meta["warning"]
            code, data = run("--search", "One")
            assert code == 6 and "Study One" in data["error"]["message"]
        serve(source.replace('<li class="card">', '<li class="new-format">', 1))
        assert run()[0] == 6
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
