#!/usr/bin/env python3
"""Offline featured podcast search checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixture, page
from contract_test import audit_skill


def invoke(code=0, term="history", content=None, error=None):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=page(SAMPLE) if content is None else content,
                      side_effect=error), redirect_stdout(out):
        assert cli.main([term, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not doc["results"] and doc["error"]["code"] == code
    return doc


def checks():
    fixture()
    assert invoke()["meta"]["returned"] == 2
    for term in ("FRENCH", "例子", "Hidden", "sample section", " & "):
        assert invoke(term=term)["meta"]["returned"] == 1
    invoke(2, " ")
    invoke(2, "unlisted")
    body = page(SAMPLE)
    assert invoke(term="example and sample")["results"][0]["kind"] == "collection"
    assert invoke(term="french")["results"][0]["matched_fields"] == ["path"]
    card = ('<section data-testid="AudioPlaylistShelf-1">'
            '<span data-testid="series-audio-language">Māori</span>'
            '<span data-testid="series-itunes-category">Health &amp; Fitness</span>')
    marked = body.replace("<h2>Sample section</h2>", "<h2>Sample section</h2>" + card)
    marked = marked.replace("</main>", "</section></main>")
    entry, = invoke(term="maori", content=marked)["results"]
    assert entry["audio_language"] == "Māori" and entry["category"] == "Health & Fitness"
    assert entry["title"] == "例子" and entry["matched_fields"] == ["audio_language"]
    assert invoke(term="health and fitness", content=marked)["results"][0]["matched_fields"] == ["category"]
    assert invoke(term="history", content=marked)["results"][0]["audio_language"] is None
    with patch.object(cli, "fetch_text", return_value=marked), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["health and fitness"]) == 0
    assert "Māori | Health & Fitness | Matched category" in out.getvalue()
    hidden = marked.replace('<span data-testid="series-audio', '<span hidden data-testid="series-audio')
    assert invoke(term="例子", content=hidden)["results"][0]["audio_language"] is None
    changed = body.replace("/podcast/example", "/other/example", 2)
    assert "Hidden example" in invoke(content=changed)["meta"]["skipped"][0]
    invoke(6, "french", changed)
    invoke(6, "unlisted", body.replace("</main>", "<p>Podcasts unavailable</p></main>"))
    changed = body.replace(">Hidden example<", ">Unavailable<")
    assert "Unavailable" in invoke(content=changed)["meta"]["skipped"][0]
    invoke(6, "unlisted", body.replace("</main>", "<a rel = 'next' href='?page=2'>Next</a></main>"))
    invoke(6, "history", '<head><link rel="next" href="?page=2"></head>' + body)
    invoke(6, "history", body.replace("</main>", '<a rel="nofollow next">Next</a></main>'))
    invoke(6, "unlisted", body.replace("</main>", '<nav class="pagination"><a href="?page=2">2</a></nav></main>'))
    # Labels on a damaged card cannot be attributed to two different series.
    second = dict(SAMPLE[2], elementText="Other", tileNumber=2, clickURL="/audio/podcast/other")
    extra = page([second]).split("</h2>")[1].split("</main>")[0]
    ambiguous = marked.replace("</section>", extra + "</section>")
    assert invoke(term="例子", content=ambiguous)["results"][0]["audio_language"] is None
    invoke(6, "maori", ambiguous)
    # Restore the published shelf boundaries omitted from the trimmed page.
    heading, tail = body.split("<h2>Sample section</h2>")
    first = heading[heading.index("<h2>"):]
    panel = ('<div data-testid="podcast-series-block">' + first[:first.index("<a ")]
             + '<ul class="PodcastSeriesShelf-module__HDxIQa__stackedTileList"></ul></div>')
    mixed = body.replace(first, panel)
    info = invoke(term="例子", content=mixed)
    assert len(info["results"]) == 1 and "Could not verify featured links for History" in info["meta"]["note"]
    empty = mixed.replace("<h2>Sample section</h2>" + tail[:tail.index("</main>")],
                          '<div data-testid="podcast-series-playlist-block"><h2>Sample section</h2>'
                          '<div data-testid="playlist-carousel"></div></div>')
    invoke(6, content=empty)
    invoke(6, "history", mixed)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "", cli.BASE + "/audio")):
        assert cli.lookup(["history"])["error"]["code"] == 6
    promo = dict(SAMPLE[0], elementType="PromoBlock")
    banner = page([promo]).split('<main id="main-content">')[1].split('</main>')[0]
    invoke(6, content=empty.replace("</main>", banner + "</main>"))
    for bad in (empty.replace(panel, "<script>" + panel + "</script>" + panel.replace("</ul>", "Failure</ul>")),
                empty.replace(panel, "<div hidden>" + panel + "</div>"),
                empty.replace("</ul>", "Unavailable</ul>"), empty.replace("</ul>", "<li>Other</li></ul>"),
                empty.replace("</main>", "<a rel='next'></a></main>"), body.replace("<a ", "<div "),
                "", page([]), body[:-8], body.replace("SBS Podcasts", "Other"),
                body.replace("</main>", '<a rel="next">Next</a></main>')):
        invoke(6, content=bad)
    for old, new in (("<span>", "<span hidden>"), ("<span>", '<span style="display:none">'),
                     (">Hidden example<", ">Changed<"), ("data-clickevent=", "data-wrong="),
                     ('href="/language/', 'href="https://example.org/language/')):
        bad = body.replace(old, new, 1)
        m = invoke(content=bad)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 1
        invoke(6, "french", bad)
    for heading in ("<h2>Newly added</h2>", "<h2><del>History</del></h2>", "<h2 hidden>History</h2>", ""):
        changed = body.replace("<h2>History</h2>", heading)
        m = invoke(term="例子", content=changed)["meta"]
        assert m["returned"] == 1 and m["skipped_count"] == 2
        invoke(6, "History", changed)
    for attr in ("hidden", 'aria-hidden = "true"', 'style="display: none"', 'style="visibility:hidden"'):
        heading = body.replace("<h2>History</h2>", f'<a data-variant="isolatedLink" {attr}><h2>History</h2></a>')
        assert invoke(term="例子", content=heading)["meta"]["skipped_count"] == 2
        invoke(6, "History", heading)
        tile = body.replace("<a ", f'<div data-testid="stacked-tile" {attr}><a ', 1).replace("</a>", "</a></div>", 1)
        m = invoke(content=tile)["meta"]
        assert m["returned"] == 1 and m["skipped_count"] == 1 and m["total"] == 3
        invoke(6, "French", tile)
    hidden_heading = body.replace("<h2>History</h2>", "<!--<h2>History</h2>-->")
    assert invoke(term="例子", content=hidden_heading)["meta"]["skipped_count"] == 2
    invoke(6, "History", hidden_heading)
    hidden_link = body.replace("<a ", "<!--<a ", 1).replace("</a>", "</a>-->", 1)
    m = invoke(content=hidden_link)["meta"]
    assert m["returned"] == 1 and m["total"] == 2 and not m["skipped_count"]
    invoke(2, "French", hidden_link)
    invoke(6, content=hidden_link.replace("-->", "", 1))
    entries = deepcopy(SAMPLE)
    entries.append(entries[0])
    assert invoke(content=page(entries))["meta"]["skipped_count"] == 2
    assert "Hidden example" in invoke(content=page(entries))["meta"]["skipped"][0]
    entries[-1] = dict(entries[0], rowNumber=3, sectionName="Other")
    assert invoke(term="french", content=page(entries))["meta"]["returned"] == 2
    entries.append(dict(entries[2], elementText="More"))
    assert invoke(content=page(entries))["meta"]["total"] == 4
    invoke(4, error=cli.nzfetch.Blocked("403"))
    assert invoke(4, error=cli.nzfetch.RateLimited("429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
