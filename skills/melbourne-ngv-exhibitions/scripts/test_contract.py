#!/usr/bin/env python3
"""Offline repository and NGV contracts."""
from datetime import datetime
import json
import sys
from pathlib import Path

from smoke_test import fixtures, card, cli, run, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_grid():
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 2, 3)

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    source = ('<section data-section-label="whats-on-listing">'
              + "".join(card(*row) for row in sample) + "</section></html>")
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_page", return_value=source) as fetch:
        for place in ("Ian Potter Centre", "The Ian Potter Centre: NGV Australia", "“NGV–Austrālia”"):
            code, data = run("--venue", place, "--period", "current", "--admission", "free")
            assert code == 0 and [r["title"] for r in data["results"]] == ["Study Four"]
        assert run("--admission", "ticketed")[1]["results"][0]["title"] == "Study One"
        assert run("--period", "upcoming", "--admission", "free entry")[1]["meta"]["returned"] == 1
        assert run("--venue", "Touring", "--admission", "free")[0] == 2
        fetch.return_value = source.replace("&ndash;", "—")
        assert run()[1]["meta"]["returned"] == 4
        for old, new in (("3 Feb", "2 Feb"), ("ticketed", "donation"), ("Study One", ""),
                         ("rd-card__info", "changed"), ("sample-a", "bad!"), ("Study One", "�")):
            fetch.return_value = source.replace(old, new, 1)
            code, data = run()
            meta = data["meta"]
            assert not code and meta["partial"] and meta["skipped_count"] == 1
            assert meta["skipped"][0].startswith("card 1") and "Skipped 1" in meta["warning"]
            assert meta["total"] == 4 and meta["returned"] == 3
            assert run("--search", "Study One")[0] == 6
        fetch.return_value = source.replace("Upcoming", "Current")
        assert run()[1]["meta"]["skipped"] == ["card 2 (Study Two)"]
        fetch.return_value = source.replace("sample-b", "sample-c")
        assert run()[1]["meta"]["skipped"] == ["card 2 (Study Two)", "card 3 (Study Three)"]
        # An ongoing card alone provides no evidence the programme is current.
        fetch.return_value = source.replace(" 27", " 25")
        assert run()[0] == 6
        for attr in ('rel = "next"', 'rel="alternate next"', 'REL="NEXT"'):
            fetch.return_value = source.replace("</html>", f'<link {attr} href="?page=2"></html>')
            assert run()[0] == 6


if __name__ == "__main__":
    check_grid()
    empty = b'<section data-section-label="whats-on-listing"></section></html>'
    for body in (empty, b"", empty.replace(b"</section>", b"Maintenance</section>")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.URL)) as fetch:
            assert run()[0] == 6
            assert fetch.call_args.kwargs["timeout"] == 60
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", cli.ROOT)):
        assert "redirected" in run()[1]["error"]["message"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", cli.URL.rstrip("/"))):
        assert cli.fetch_page() == "page"
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
