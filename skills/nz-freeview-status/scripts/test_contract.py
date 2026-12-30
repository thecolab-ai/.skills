#!/usr/bin/env python3
"""Exercise the Freeview tab and panel markup with synthetic service notices."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PARTS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def fixture():
    tabs, panels = [], []
    for key, name in cli.SERVICES.items():
        def fill(part):
            return PARTS[part].replace("KEY", key).replace("SERVICE", name).replace("STATE", key + " test")

        tabs.append(fill("tab"))
        body = f"<p>{name}&nbsp;example</p>"
        if key == "streaming":
            body += "<ul><li>Test A</li><li>Test B &amp; C</li></ul><hr><p>First<br>second</p>"
        panels.insert(0, fill("panel") + body + "</div></div>")
    return ('<html><title>Network Status | Freeview</title><main>'
            '<div class="js block-template-network-tabs"><div class="tab">' + "".join(tabs)
            + '</div>' + "".join(panels) + '</div></main></html>')


def checks():
    page = fixture()
    with patch.object(cli, "fetch", return_value=page) as fetch:
        assert cli.run(["--service", "unknown"])["error"]["code"] == 2
        fetch.assert_not_called()
        result = cli.run([])
        m = result["meta"]
        assert m["total"] == m["returned"] == 4 and m["paging_complete"] and not m["partial"]
        assert m["retrieved_at"].endswith("Z") and m["latest_data"] is None
        assert m["source_url"] == cli.URL
        for row in result["results"]:
            assert row["label"] == row["service"].lower() + " test"
            assert row["notices"][0] == row["service"] + " example"
        stream, = cli.run(["--service", "Streaming"])["results"]
        assert stream["notices"][1:] == ["Test A", "Test B & C", "First second"]
        for bad in (page.replace("uhf test", "other", 1), page.replace("UHF&nbsp;example", ""),
                    page.replace("UHF&nbsp;example", '<span style="visibility: hidden">old</span>'),
                    page.replace("UHF&nbsp;example", '<template>obsolete</template>'),
                    page.replace("UHF&nbsp;example", "<del>obsolete</del>"),
                    page.replace("UHF&nbsp;example", "UHF \ufffd"),
                    page.replace('id="uhf" class="tab-content"', 'id="uhf" class="old"')):
            fetch.return_value = bad
            data = cli.run([])
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["skipped"][0].startswith("UHF:")
            assert data["results"] == result["results"][1:]
            assert cli.run(["--service", "uhf"])["error"]["code"] == 6
        for bad in ("", page[:-10], page.replace("</main>", '<a rel="next"></a></main>'),
                    page.replace('id="uhf"', 'id="extra"'), page.replace("</button>", "")):
            fetch.return_value = bad
            assert cli.run([])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        assert cli.run([])["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("block")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


def check_empty_listing():
    page = fixture()
    for blank in ("", "<ul></ul>"):
        damaged = page.replace("<p>UHF&nbsp;example</p>", blank)
        with patch.object(cli, "fetch", return_value=damaged):
            for args in ([], ["--service", "uhf"]):
                result = cli.run(args)
                assert result["results"][0] == dict(service="UHF", label="uhf test", notices=[])
                assert result["meta"]["partial"] and "Reception unknown" in result["meta"]["note"]
                assert len(result["results"]) == (1 if args else 4)
    for blank in ("unavailable", "<p></p>", '<ul hidden=""></ul>'):
        damaged = page.replace("<p>UHF&nbsp;example</p>", blank)
        with patch.object(cli, "fetch", return_value=damaged):
            assert cli.run(["--service", "uhf"])["error"]["code"] == 6
            result = cli.run([])
            assert result["meta"]["partial"] and len(result["results"]) == 3
    empty = re.sub(r'(<div class="rich-text">).*?</div>', r'\1</div>', page, flags=re.S)
    with patch.object(cli, "fetch", return_value=empty):
        report = cli.run([])
        assert len(report["results"]) == 4 and all(r["notices"] == [] for r in report["results"])
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0 and "no notices listed" in out.getvalue()
    for listing in (empty, page):
        for extra in ("<p>Unable to load results</p>", "<p>Under maintenance</p>", "<a rel=next>Next</a>"):
            with patch.object(cli, "fetch", return_value=listing.replace("<main>", "<main>" + extra, 1)):
                assert cli.run([])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=page.replace("UHF&nbsp;example", "UHF temporarily unavailable")):
        assert cli.run(["--service", "uhf"])["results"][0]["notices"] == ["UHF temporarily unavailable"]
    with patch.object(cli, "fetch", return_value=page.replace("rich-text", "changed")):
        assert cli.run([])["error"]["code"] == 6


def check_redirects():
    url = cli.URL
    body = fixture()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url.removesuffix("/"))):
        assert cli.fetch(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URL + "archive/")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    report = audit_skill(ROOT)
    checks()
    report["checks"].append("Freeview tab labels and notices")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
