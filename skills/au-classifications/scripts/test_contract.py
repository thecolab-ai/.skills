#!/usr/bin/env python3
"""Offline coverage, date, title and failure checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE["feed"], failure=None):
    with patch.object(cli, "fetch_text", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    hit = invoke("games", "--contains", "FOOTY")
    assert invoke("games", "--contains", "Fóo’ty")["results"] == hit["results"]
    assert hit["results"][0]["media_type"] == "PC, Multi Platform"
    marked = SAMPLE["feed"].replace("Footy Bash", "Fān™: Favorites – 1")
    assert invoke("games", "--contains", "“Fan: Favourites - 1”", feed=marked)["results"][0]["title"] == "Fān™: Favorites – 1"
    invoke("games", "--contains", "™", expected=2)
    assert invoke("games", "--contains", "™", feed=marked)["results"][0]["title"] == "Fān™: Favorites – 1"
    invoke("games", "--contains", "™", feed=SAMPLE["feed"].replace("Footy Bash", "Outmatch"), expected=2)
    british = SAMPLE["feed"].replace("Footy Bash", "Favourites")
    assert invoke("games", "--contains", "favour", feed=british)["results"][0]["title"] == "Favourites"
    assert invoke("games", "--contains", "fantm:", feed=marked)["results"][0]["title"] == "Fān™: Favorites – 1"
    blank = SAMPLE["feed"].replace("Author: Not Specified", "Author: ")
    row = invoke("games", feed=blank)["results"][0]
    assert "author" not in row and row["publisher"] == "Not Specified"
    credits = SAMPLE["feed"].replace("Author: Not Specified, Publisher: Not Specified",
                                     "Author: One, Two, Publisher: Three, Inc., Year: 2027")
    game = invoke("games", feed=credits)["results"][0]
    assert (game["author"], game["publisher"], game["year"]) == ("One, Two", "Three, Inc.", "2027")
    films = SAMPLE["feed"].replace("Computer Games", "Films").replace("Author:", "Director/Creator:").replace(
        "Publisher:", "Producer:")
    film = invoke("films", feed=films)["results"][0]
    assert film["director_creator"] == film["producer"] == "Not Specified" and "year" not in film
    extra = {"year": "Year of production", "duration": "Duration", "version": "Version",
              "developer": "Developer", "publisher": "Publisher", "country": "Country of origin",
              "language": "Language", "alternative_titles": "Alternative titles"}
    fields = "".join(f'<span class="views-label views-label-field-test">{label}</span>'
                     f'<div class="field-content">Example {key}</div>' for key, label in extra.items())
    fields += ('<strong class="views-label views-label-field-violence-webviolence">Violence</strong>'
               '<div class="field-content">Running &amp; jumping</div>')
    full = invoke("title", "footy-bash-0", feed=SAMPLE["page"].replace("</html>", fields + "</html>"))["results"][0]
    assert all(full[key] == "Example " + key for key in extra)
    assert full["content_notes"] == [{"topic": "Violence", "text": "Running & jumping"}]
    with patch.object(cli, "fetch_text", return_value=SAMPLE["page"].replace("</html>", fields + "</html>")), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["title", "footy-bash-0"]) == 0
    assert "Running & jumping" in out.getvalue() and "Example developer" in out.getvalue()
    old = invoke("games", feed=SAMPLE["feed"].replace("2026 18:", "2009 18:"))
    assert "seven days" in old["meta"]["notice"]
    feed = SAMPLE["feed"]
    item = feed[feed.index("<item>"):feed.index("</item>") + 7]
    second = item.replace("Footy Bash", "Other title").replace("footy-bash-0", "other-title")
    for broken in [item.replace("Consumer advice:", "Changed:"), item.replace("Sat, 07 Nov 2026 18:15:01 +0000", ""),
                   item.replace("Footy Bash", "\ufffd"), item.replace("/titles/", "/other/")]:
        mixed = feed.replace(item, broken + second)
        good = invoke("games", feed=mixed)
        meta = good["meta"]
        assert meta["listed"] == 2 and meta["returned"] == 1 and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["position"] == 1 and good["results"][0]["slug"] == "other-title"
        absent = invoke("games", "--contains", "footy", feed=mixed, expected=6)
        assert absent["meta"]["skipped_count"] == 1
    repeated = invoke("games", feed=feed.replace(item, item + second + item))
    assert repeated["meta"]["skipped_count"] == 1 and repeated["meta"]["returned"] == 2
    conflict = invoke("games", feed=feed.replace(item, item + second + item.replace("General", "Mature")))
    assert conflict["meta"]["skipped_count"] == 2 and conflict["results"][0]["slug"] == "other-title"
    invoke("games", "--contains", "missing", expected=2)
    invoke("games", "--contains", " ", expected=2)
    invoke("title", "../path", expected=2)
    invoke("films", expected=6)
    page = SAMPLE["page"]
    assert invoke("title", "footy-bash-0", feed=page)["results"][0]["classification_number"] == "CLAS-1608214"
    absolute = page.replace('href="/titles/', 'href="' + cli.TITLES)
    assert invoke("title", "footy-bash-0", feed=absolute)["results"][0]["classification"] == "G"
    for wrong in [absolute.replace("www.classification.gov.au", "example.org"),
                  absolute.replace("footy-bash-0", "footy-bash-01"), absolute.replace("https:", "http:")]:
        invoke("title", "footy-bash-0", feed=wrong, expected=6)
    invoke("title", "footy-bash", feed=page, expected=6)
    invoke("title", "footy-bash-0", feed=page.replace("label-field-key", "unknown"), expected=6)
    for old, new in [("Consumer advice:", "Changed:"), ("</rss>", ""), ("2026 18:", "2999 18:"),
                     ("<item>", '<link rel="next"/><item>'), ("item>", "entry>")]:
        invoke("games", feed=SAMPLE["feed"].replace(old, new), expected=6)
    invoke("games", expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke("games", expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke("games", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


def check_empty():
    root = cli.ET.fromstring(SAMPLE["feed"])
    channel = root.find("channel")
    for item in channel.findall("item"):
        channel.remove(item)
    empty = cli.ET.tostring(root, encoding="unicode")
    data = invoke("games", feed=empty)
    assert data["results"] == [] and "No decisions listed" in data["meta"]["notice"]
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["games"]) == 0
    assert "No decisions listed" in out.getvalue() and data["meta"]["source_url"] in out.getvalue()
    for extra in ("<error>Unavailable</error>", "<link rel='next'/>", "<total>1</total>", "Unable to load"):
        invoke("games", feed=empty.replace("</channel>", extra + "</channel>"), expected=6)
    invoke("games", feed=SAMPLE["feed"].replace("item>", "entry>"), expected=6)


def check_redirects():
    url = cli.ROOT + "rss.xml?category=C"
    body = SAMPLE["feed"].encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.ROOT + "rss.xml/?category=C")):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.ROOT + "rss.xml")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    main()
