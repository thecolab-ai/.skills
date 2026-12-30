#!/usr/bin/env python3
"""Offline repository and Hamilton Arts Festival contracts."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.LINEUP
    equivalent = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in (cli.HOME, cli.HOME + "events-2026"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


def check_cards(sample):
    home = "<html>2 EVENTS<br/></html>"

    def query(page, *args):
        with patch.object(cli, "fetch_page", side_effect=[page, home]):
            return run(*args)

    code, data = query(sample, "--search", "Te Ha's walking-group", "--on", "2027-02-21")
    row, = data["results"]
    assert not code and row["description"] == "Meet Te Hā’s walking–group & friends."
    assert query(sample, "--search", "Hikoi")[1]["results"] == [row]
    assert query(sample, "--search", "Te Ha", "--category", "Comedy")[0] == 2
    assert query(sample, "--title", "Te Ha")[0] == 2
    assert query(sample, "--search", " ’– ")[0] == 2
    for rel in ("'nofollow NEXT'", "next", '"next alternate"'):
        paged = sample.replace("</main>", f'<a rel = {rel} href="?page=2">More</a></main>')
        assert query(paged, "--title", "unknown")[0] == 6
    # Older cards had all the date and title fields but no summary.
    older = "\n".join(line for line in sample.splitlines() if 'class="text-size-small"' not in line)
    code, data = query(older, "--title", "Hīkoi", "--on", "2027-02-21", "--category", "HamLit")
    assert not code and data["results"] == [dict(row, description=None)]
    assert data["meta"]["latest_data"] == "2027-02-28"
    assert query(older, "--title", "unknown")[0] == 2
    assert query(older, "--search", "unknown")[0] == 6
    assert query(older, "--search", "Festival Hub")[1]["results"][0]["title"] == "Festival Hub"
    missing = sample.replace("Music and kai.", "")
    code, data = query(missing, "--title", "Hub")
    assert not code and data["results"][0]["description"] is None
    assert "Festival Hub" in data["meta"]["warning"]
    code, data = query(missing, "--search", "walking")
    assert not code and data["meta"]["skipped"] == ["Festival Hub"]
    assert query(missing, "--search", "kai")[0] == 6
    assert query(sample.replace("text-size-small", "moved"), "--search", "kai")[0] == 6
    for broken in (sample.replace("Sun 28", "Mon 28"),
                   sample.replace('href="#" class="event-link', 'href="#" class="changed')):
        code, data = query(broken)
        assert not code and data["results"] == [row]
        meta = data["meta"]
        assert meta["listed"] == 2 and meta["returned"] == meta["skipped_count"] == 1
        assert meta["skipped"] == ["Festival Hub"] and "latest_data" not in meta
        code, error = query(broken, "--title", "Hub")
        assert code == 6 and error["meta"]["skipped"] == ["Festival Hub"]
    assert query(sample.replace("Festival Hub", ""))[1]["meta"]["skipped"] == ["Event #2"]
    duplicate = query(sample.replace("Festival Hub", row["title"]))[1]
    assert duplicate["meta"]["skipped"] == [row["title"]] and duplicate["results"] == [row]
    with patch.object(cli, "fetch_page", side_effect=[broken, home]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--search", "walking"]) == 0
    assert row["description"] in out.getvalue() and "Skipped 1" in out.getvalue() and "Festival Hub" in out.getvalue()


if __name__ == "__main__":
    check_redirects()
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/lineup.html").read_text()
    check_cards(sample)
    page = sample.split('<div class="event-item')[0] + "</main></html>"
    with patch.object(cli, "fetch_page", side_effect=[page, "<html>10 DAYS<br/>0 EVENTS<br/></html>"]):
        code, empty = run()
    assert code == 0 and empty["results"] == [] and empty["meta"]["listed"] == 0
    home = "<html>10 DAYS<br/>0 EVENTS<br/></html>"
    with patch.object(cli, "fetch_page", side_effect=[page, home]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No events listed" in out.getvalue()
    for bad in (sample.replace("event-item", "changed"), page.replace("</main>", "Unavailable</main>")):
        with patch.object(cli, "fetch_page", side_effect=[bad, home]):
            assert run()[0] == 6
    with patch.object(cli, "fetch_page", return_value=""):
        assert run()[0] == 6
    assert cli.plain("Hawke’s Bay–Café") == cli.plain('Hawkes Bay Cafe')
    assert not cli.plain(' ’ ')
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
