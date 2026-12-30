#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    from unittest.mock import patch
    from smoke_test import FIXTURES
    import cli
    page = (FIXTURES / "notices.html").read_text()
    extra = ("<html><h1>Hobart Waterfront summer road closures</h1><h2>December</h2>"
             "<h2>New Years Eve</h2><p><strong>1 pm to 1 am</strong></p></html>")
    with patch.object(cli, "fetch", side_effect=[page, extra]):
        miss = cli.run(["--search", "zzmissing"])
        assert miss["error"]["code"] == 2 and miss["meta"]["source_url"] == cli.URL
    maps = extra.replace("</html>", '<p><img alt="Map" src="/files/assets/nye.png" /></p>'
                         '<p><img src="/files/assets/icon.png" /></p></html>')
    with patch.object(cli, "fetch", side_effect=[page, maps]):
        event = cli.run(["--search", "NYE"])
        assert len(event["results"]) == 1 and "Times differ" in str(event["results"][0]["issues"])
        assert event["meta"]["waterfront_page"]["maps"] == [
            dict(label="1 pm to 1 am", url="https://" + cli.HOST + "/files/assets/nye.png")]
    with patch.object(cli, "fetch", side_effect=[page.replace("Ship Street", ""), maps]), redirect_stdout(StringIO()) as out:
        assert cli.main(["--search", "NYE"]) == 0
        assert "Skipped notice 3" in out.getvalue() and "/files/assets/nye.png" in out.getvalue()
    for invalid in (page.replace("Ship Street", ""), page.replace("<li>Example", "Example"),
                    page.replace("<td>Every Sunday</td>", "")):
        with patch.object(cli, "fetch", side_effect=[invalid, extra] * 2):
            data = cli.run([])
            m = data["meta"]
            assert m["listed"] == 3 and m["returned"] == 2 and m["partial"] and m["skipped_count"] == 1
            assert m["skipped"][0]["position"] in (1, 3)
            assert cli.run(["--search", "absent"])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (page.encode(), "text/html", cli.URL), (extra.encode(), "text/html", cli.URL)]):
        assert cli.run([])["error"]["code"] == 6
    orphan = page.replace("</tbody>", "<td>Another Street</td><td>Every day</td></tbody>")
    with patch.object(cli, "fetch", side_effect=[orphan, extra]):
        assert cli.run([])["error"]["code"] == 6
    for link in ('<a REL = "next" href="?page=2">More</a>', '<link rel=next href="?page=2">',
                 '<a rel="nofollow next" href="?page=2">More</a>'):
        paged = page.replace("</html>", link + "</html>")
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (paged.encode(), "text/html", cli.URL), (extra.encode(), "text/html", cli.WATERFRONT)]):
            assert cli.run([]).get("error", {}).get("code") == 6, link
    with patch.object(cli, "fetch", side_effect=[page.replace("Ship Street</td>", "Ship Street</td></td>"), extra]):
        result = cli.run([])
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 3
    page = page.split("<tbody>")[0] + "<tbody></tbody>" + page.split("</tbody>")[1]
    for bad in (page, page.replace("<tbody>", "Unavailable<tbody>")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.run([])["error"]["code"] == 6
    assert cli.plain("Hawke’s Bay–Café") == cli.plain('Hawkes Bay Cafe')
    assert not cli.plain(' ’ ')
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
