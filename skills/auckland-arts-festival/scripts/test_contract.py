#!/usr/bin/env python3
"""Offline repository and Auckland Arts Festival contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    from unittest.mock import patch
    import cli
    from smoke_test import run

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    with patch.object(cli, "fetch_text") as fetch:
        fetch.return_value = empty
        code, data = run("--access", "caption")
        assert code == 0 and not data["results"] and "No shows listed" in data["meta"]["warning"]
        assert run("--access", "nzsl")[0] == 6
        fetch.return_value = empty + '<link rel="alternate next" href="/more">'
        assert run("--access", "caption")[0] == 6
        for bad in (empty.replace(" checked ", ' data-checked="false" '),
                    empty.replace('type="checkbox"', 'type="checkbox" type="hidden"'),
                    empty.replace('value="closed-captioning"', 'data-value="closed-captioning" value="other"'),
                    empty.replace('name="accessibility[]"', 'data-name="accessibility[]" name="genre[]"'),
                    empty.replace(' checked ', ' title="Already checked here" '),
                    empty.replace("</html>", '<a href="?page=2">2</a></html>'),
                    empty.replace("Unfortunately", "Unavailable"), empty.replace("js-events", "other"),
                    empty.replace("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = bad
            assert run("--access", "caption")[0] == 6


def check_listings():
    import cli
    from smoke_test import run
    from unittest.mock import patch

    page = (Path(__file__).parents[1] / "tests/fixtures/programme.html").read_text()
    with patch.object(cli, "fetch_text") as fetch:
        for kind in ('type="checkbox" type="hidden"', 'type="CHECKBOX"'):
            fetch.return_value = f'<input {kind} name="genre[]" value="dance" checked>' + page
            assert run()[0] == 6
        fetch.return_value = page.replace(">Free<", ">FREE EVENT<")
        code, data = run("--free")
        assert code == 0 and [r["title"] for r in data["results"]] == ["Whānau Day"]
        for option, value in (("wheelchair", "wheelchair-accessible"), ("hearing-loop", "hearing-loop"),
                              ("caption", "closed-captioning"), ("braille", "braille-large-print"),
                              ("pre-show", "pre-show-information-available"), ("touch-tours", "touch-tours")):
            fetch.return_value = f'<input type="checkbox" name="accessibility[]" value="{value}" checked>' + page
            assert run("--access", option)[0] == 0
            assert f"%22{value}%22" in fetch.call_args.args[0]
            fetch.return_value = page
            assert run("--access", option)[0] == 6
        for broken in (page.replace("14 March", "10 March"), page.replace(">Coil</h3>", "></h3>"),
                       page.replace("Rangatira, Q Theatre", "")):
            fetch.return_value = broken
            code, data = run()
            meta = data["meta"]
            assert code == 0 and meta["partial"] and meta["listed"] == 2 and meta["matches"] == 1
            assert meta["skipped_count"] == 1 and meta["skipped"][0]["event_url"].endswith("/coil")
            assert meta["skipped"][0]["title"] == ("Coil" if ">Coil</h3>" in broken else None)
            assert data["results"][0]["title"] == "Whānau Day"
            assert run("--search", "Coil")[0] == 6


def check_redirects():
    import cli
    from unittest.mock import patch

    url = cli.programme_url("nzsl")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.replace("%5B", "%5b"))
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.URL)
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_listings()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
