#!/usr/bin/env python3
"""Offline repository and Kāpiti field contracts."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, run, sample_board

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_board():
    sample, page = sample_board()
    page = page.replace('class="statusbox-content">', 'class="statusbox-content"><p>Drainage &amp; repairs.</p>')
    field = sample["field"]
    extra = field.replace("Sports Field", "Touch Field").replace("closed", "open").replace("Closed", "Open")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"Maintenance", "text/html", cli.BOARD)
        assert run()[0] == 6
        fetch.return_value = (page.encode(), "text/html", cli.BOARD + "?page=2")
        assert run()[0] == 6
        fetch.return_value = (page.encode(), "text/html", cli.BOARD)
        meta = run()[1]["meta"]
        assert not meta["partial"] and meta["skipped_count"] == 0
        assert meta["page_notices"] == [{"heading": meta["page_notice_headings"][0], "text": "Drainage & repairs."}]
        for bad in (page.replace("</main>", '<a href="?page=2">Next</a></main>'),
                    page.replace("Drainage", "<del>Reopened</del> Drainage")):
            fetch.return_value = (bad.encode(), "text/html", cli.BOARD)
            assert run()[0] == 6
        styled = page.replace("Campbell Park sports", "<strong>Campbell Park</strong> sports")
        fetch.return_value = (styled.encode(), "text/html", cli.BOARD)
        assert run()[1]["meta"]["page_notices"] == meta["page_notices"]
        nested = page.replace("<p>", "<div><p>").replace("</p>", "</p></div><p>More details.</p>")
        fetch.return_value = (nested.encode(), "text/html", cli.BOARD)
        assert run()[1]["meta"]["page_notices"][0]["text"] == "Drainage & repairs. More details."
        for bad in (extra.replace("Open", "Closed"), extra.replace("open", "unknown"), extra + extra):
            fetch.return_value = (page.replace(field, field + bad).encode(), "text/html", cli.BOARD)
            code, data = run()
            m = data["meta"]
            n = 2 if bad == extra + extra else 1
            assert code == 0 and m["partial"] and m["skipped_count"] == n and m["listed"] == 1 + n
            assert m["skipped"] == ["Campbell Park, Paekākāriki / Touch Field"] * n
            assert [r["field"] for r in data["results"]] == ["Sports Field"]
            assert run("--field", "Touch")[0] == 6
            with redirect_stdout(io.StringIO()) as buf:
                assert cli.main([]) == 0
            assert "Drainage & repairs." in buf.getvalue() and "Skipped" in buf.getvalue()


if __name__ == "__main__":
    check_board()
    assert cli.fold("Hawke’s Bāy–2026") == cli.fold("Hawkes Bay 2026")
    assert cli.fold(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
