#!/usr/bin/env python3
"""Offline sitemap, venue access and error contracts."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, check_fixture
from contract_test import audit_skill

PAGE = SAMPLE["page"]
INDEX = SAMPLE["index"].encode()


def invoke(code=0, page=PAGE, index=INDEX, failure=None, args=("--venue", "adelaide-gaol"), now=NOW, final=None):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = now
        searching = "--search" in args
        url = cli.INDEX if searching else cli.PREFIX + args[1]
        reply = (index if searching else page.encode(), "application/xml" if searching else "text/html", final or url)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
            result = cli.lookup(list(args))
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    assert bool(result["results"]) == (code == 0)
    return result


def check_empty():
    import re
    empty = re.sub(b"<url>.*?</url>", b"", INDEX, flags=re.S)
    search = ("--search", "gaol")
    invoke(6, args=search, index=empty)
    invoke(6, args=search, final=cli.ROOT)
    invoke(6, args=search, final=f"https://{cli.STORAGE}/other")
    invoke(6, final=cli.PREFIX + "other")
    invoke(args=search, final=f"https://{cli.STORAGE}/sitemap?version=1")
    invoke(6, args=("--search", "gaol"), index=INDEX.replace(b"/venues/", b"/other/"))


if __name__ == "__main__":
    check_empty()
    assert not cli.age_warning(366)
    assert "The newest matching venue entry is over 366 days old" in cli.age_warning(367)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    assert invoke()["meta"]["returned"] == 6
    # A broken first wrapper used to hide a conflicting note ahead of the first intact one.
    orphan = '<h3 class="type--body">Entrance</h3><p>Steps only.</p>'
    partial = invoke(page=PAGE.replace("</summary>", "</summary>" + orphan))
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["heading"] == "Entrance"
    assert "Entrance" in partial["meta"]["missing_headings"]
    damaged = PAGE.replace("Toilet facilities", "Entrance").replace('aria-label="Tick"', '', 1)
    assert "Entrance" in invoke(page=damaged)["meta"]["missing_headings"]
    invoke(6, PAGE.replace("</details>", "<a rel = next href='?page=2'>Next</a></details>"))
    shows = '<a href="?page=2#events" rel="next">2</a>'
    assert invoke(page=PAGE.replace("</html>", shows + "</html>"))["meta"]["paging_complete"]
    invoke(6, PAGE.replace("</details>", '<a href="?page=2" rel="next">2</a></details>'))
    before, _, food = PAGE.rpartition('<div class="venue--accessible-item">')
    assert "Food and Drink" in food
    short = before + food.split("</div> </div>", 1)[1]
    data = invoke(page=short)
    assert data["meta"]["returned"] == 5 and data["meta"]["missing_headings"] == ["Food and Drink"]
    assert data["meta"]["partial"] and "Food and Drink" in data["meta"]["warning"]
    no_address = short.split("</h1>")[0] + "</h1>" + short.split("</p>", 1)[1]
    data = invoke(page=no_address)
    assert data["meta"]["venue"] == "Adelaide Gaol" and data["meta"]["address"] is None
    assert "address" in data["meta"]["warning"] and len(data["results"]) == 5
    invoke(6, PAGE.split("</summary>")[0] + "</summary></details></html>")
    search = ("--search", "Emily grace")
    assert invoke(index=gzip.compress(INDEX), args=search)["meta"]["latest_data"] == "2026-12-22T15:16:29+10:30"
    cathedral = INDEX.replace(b"grace-emily-hotel", b"st-peter-s-cathedral")
    for query in ("St. Pēter’s Cathedral", "Peters—Cathedral"):
        row, = invoke(index=cathedral, args=("--search", query))["results"]
        assert row["slug"] == "st-peter-s-cathedral"
    invoke(2, args=("--search", " . & "))
    for damaged in (INDEX.replace(b"2026-12-01", b"bad"), INDEX.replace(b"adelaide-gaol", b"bad slug"),
                    INDEX.replace(b"adelaide-gaol", b"grace-emily-hotel"),
                    INDEX.replace(b"<url>", b"<url/><url>", 1)):
        meta = invoke(index=damaged, args=search)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0]["url"]
        miss = invoke(6, index=damaged, args=("--search", "unknown"))
        assert miss["meta"]["skipped"] == meta["skipped"]
    invoke(2, args=("--search", "unknown"))
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    invoke(2, failure=missing)
    invoke(5, args=search, failure=missing)
    invoke(2, args=("--venue", "../"))
    invoke(6, args=("--venue", "other"))
    invoke(6, args=search, index=gzip.compress(INDEX)[:-3])
    invoke(6, args=search, index=INDEX.replace(b"urlset", b"sitemapindex"))
    assert "366 days" in invoke(args=search, index=INDEX.replace(b"2026-", b"2024-"))["meta"]["warning"]
    assert "have passed" in invoke(now=NOW.replace(year=2027))["meta"]["warning"]
    photo = ('<div class="venue--accessible-item"><icon aria-label="Info" data-icon="info"></icon>'
             '<div class="venue--accessible-item-content compressed-basic"><h3 class="type--body">'
             'Toilet facilities</h3><img src="photo.jpg"></div></div>')
    data = invoke(page=PAGE.replace("</summary>", "</summary>" + photo))
    assert data["meta"]["photo_labels_omitted"] == ["Toilet facilities"] and len(data["results"]) == 6
    assert data["meta"]["photo_descriptions"] == []
    described = photo.replace("<img ", '<img alt="Ramp &amp; side door" ')
    data = invoke(page=PAGE.replace("</summary>", "</summary>" + described))
    assert data["meta"]["photo_descriptions"] == [{"heading": "Toilet facilities", "text": "Ramp & side door"}]
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--venue", "adelaide-gaol"]) == 0
        assert "Photo description | Ramp & side door" in out.getvalue()
    video = photo.replace("Toilet facilities", "Access videos").replace('<img src="photo.jpg">', '<iframe></iframe>')
    data = invoke(page=PAGE.replace("</summary>", "</summary>" + video))
    assert data["meta"]["video_labels_omitted"] == ["Access videos"] and len(data["results"]) == 6
    for old, new, count in [("Entrance", "changed", 1), ("Toilet facilities", "Entrance", 2),
                            ('class="venue--accessible-item"', 'class="other"', 1),
                            ('data-icon="tick"', 'data-icon="cross"', 1), ('aria-label="Tick"', '', 1),
                            ("No box office available at this venue.", "", 1)]:
        partial = invoke(page=PAGE.replace(old, new, 1))
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == count and meta["returned"] == 6 - count
        assert all(item["heading"] for item in meta["skipped"])
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--venue", "adelaide-gaol"]) == 0
        assert "Skipped 1" in err.getvalue() and "Box Office" in err.getvalue()
    for old, new in [("</html>", ""), ("2027", "2030"), ("<icon ", "<unrecognised "),
                     ("</html>", '<a rel="next"></a></html>')]:
        assert old in PAGE
        invoke(6, PAGE.replace(old, new))
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(4, args=search, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
