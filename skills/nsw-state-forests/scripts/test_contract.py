#!/usr/bin/env python3
"""Offline forest directory and malformed page checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli, "fetch_text", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def check_filters():
    url = "https://www.forestrycorporation.com.au/__data/assets/pdf_file/0001/1/List.pdf"
    page = SAMPLE.replace("</h2>", f'</h2><a href="{url}">Full list of State forests</a>')
    data = invoke("--place", "Ārmidale–Forest Park", "--facility", "“Walking tracks”",
                  "--facility", "toilet", "--facility", "Designated mntn bike track", feed=page)
    assert data["meta"]["full_list_url"] == url
    assert url in invoke("--place", "unknown", feed=page, expected=2)["error"]["message"]
    assert invoke(feed=page.replace("www.forestrycorporation.com.au", "example.org"))["meta"]["full_list_url"] is None
    invoke("--facility", "Camping", expected=2)
    all_icons = page.replace("g-color-grey", "g-color-primary")
    for label, icon in (("Camping", "Camping and picnics"), ("authorised hunting", "Hunting"),
                        ("caravan sites", "Caravan site"), ("picnic areas", "Picnic area"),
                        ("lookout", "Lookouts"), ("4WD track", "4WD tracks"), ("fireplaces", "Fireplace")):
        assert icon in invoke("--facility", label, feed=all_icons)["results"][0]["highlighted"]
    for prefix in ("Service temporarily unavailable", "Showing 1 results"):
        invoke(feed=prefix + page, expected=6)


def check_partial():
    other = SAMPLE[SAMPLE.index('<div class="mb-4">'):].replace("Armidale", "Example").replace(
        "armidale", "example").replace("showOnMap(1)", "showOnMap(2)").replace(",1)", ",2)")
    for bad in ("Walking track", "g-color-grey", "Includes:", "Example Forest Park"):
        page = SAMPLE.replace("</html>", other.replace(bad, "\ufffd" if "Park" in bad else "changed", 1))
        data = invoke(feed=page)
        assert data["meta"]["listed"] == 2 and data["meta"]["returned"] == 1
        assert data["meta"]["skipped"] == ["Example State Forest"] and data["meta"]["skipped_count"] == 1
        assert data["results"][0]["forest"] == "Armidale State Forest"
        invoke("--place", "Example", feed=page, expected=6)
        with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert "Skipped 1 Example State Forest" in out.getvalue()


def check_boundaries():
    for link in (cli.URL + "?page=2", "/visit/forests/page/2/"):
        invoke(feed=SAMPLE.replace("</html>", f'<a href="{link}">2</a></html>'), expected=6)
    invoke(feed=SAMPLE.replace(",1)</script>", ",2)</script>"), expected=6)


def main():
    check_boundaries()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    check_filters()
    check_partial()
    blank = SAMPLE.split('<div class="mb-4">')[0] + "</html>"
    invoke(feed=blank.replace("State forests list", "Other"), expected=6)
    invoke(feed=blank.replace("</html>", "Includes:</html>"), expected=6)
    invoke(feed=SAMPLE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>'), expected=6)
    invoke(feed=SAMPLE.replace('</html>', '<a href="?page=2">2</a></html>'), expected=6)
    invoke(feed=blank, expected=6)
    invoke(feed="<link rel='next'>" + blank, expected=6)
    assert invoke("--place", "forest PARK", "--facility", "toilets", "--facility", "Walking track")["meta"]["returned"] == 1
    assert invoke(feed=SAMPLE.replace("Armidale Forest Park", ""))["results"][0]["includes"] is None
    invoke("--place", "unknown", expected=2)
    invoke("--place", " ", expected=2)
    invoke("--facility", "2WD access", expected=2)
    invoke("--facility", "Unknown", expected=2)
    for old, new in [("g-color-grey", "changed"), ("Walking track", "path"), ("</html>", ""),
                     ("addMarker", "changed"), ("</html>", '<a rel="next"></a></html>')]:
        invoke(feed=SAMPLE.replace(old, new, 1), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


def check_redirects():
    for final, code in ((cli.URL + "/", 0), (cli.URL + "?page=2", 6)):
        reply = (SAMPLE.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == code


if __name__ == "__main__":
    check_redirects()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    main()
