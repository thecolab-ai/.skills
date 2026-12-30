#!/usr/bin/env python3
"""Offline tests for Te Aka spelling, meanings, search coverage and errors."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/word.html").read_text(encoding="utf-8")


def invoke(code, response, *args, final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", final or url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "word", "123")
    row, = data["results"]
    assert row["headword"] == "ā" and row["pronunciation_listed"]
    assert row["senses"] == [{"number": 1, "text": "(verb) first."},
                             {"number": 2, "text": "(noun) second & third."}]
    assert data["meta"]["entry_date"] is None and "latest_data" not in data["meta"]
    found = invoke(0, PAGE, "search", "a\u0304", final=cli.SITE + "/search/?keywords=%c4%81")
    invoke(6, PAGE, "word", "123", final=cli.SITE + "/word/234")
    assert found["meta"]["source_url"].endswith("keywords=%C4%81")
    assert found["meta"]["paging_complete"] is None and "senses" not in found["results"][0]
    definitions = invoke(0, PAGE, "search", "ā", "--meanings")
    assert definitions["results"] == data["results"]
    second = PAGE[PAGE.index("<section"):].replace("123", "456").replace(">ā", ">kōrero")
    for bad in (second.replace("word-audio-456", "word-audio-7"), second.replace("kōrero", "kōre�ro"),
                second.replace('title="Link to this word"', ""), second.replace("2.</strong>", "3.</strong>")):
        mixed = PAGE.replace("</html>", bad)
        partial = invoke(0, mixed, "search", "ā", "--meanings")
        assert partial["results"] == data["results"] and partial["meta"]["partial"]
        assert partial["meta"]["skipped_count"] == 1 and "entry 2: kōre" in partial["meta"]["skipped"][0]
        invoke(6, mixed, "word", "123")
    duplicate = invoke(0, PAGE.replace("</html>", second.replace("</html>", "") + second), "search", "ā")
    assert duplicate["results"] == found["results"] and duplicate["meta"]["skipped_count"] == 2
    # A bad audio control doesn't remove the conflicting link to the same entry.
    broken = second.replace("word-audio-456", "word-audio-7")
    mixed = PAGE.replace("</html>", second.replace("</html>", "") + broken)
    assert invoke(0, mixed, "search", "ā")["results"] == found["results"]
    invoke(6, PAGE.replace("123", "0"), "search", "ā")
    invoke(6, PAGE.replace("123", "1000000000"), "search", "ā")
    no_audio = "\n".join(line for line in PAGE.splitlines() if "audio" not in line)
    no_audio = no_audio.replace('class="title  "', 'class="title no-audio "')
    more = no_audio.replace("</html>", '<section class="loader"></section></html>')
    result = invoke(0, more, "search", "ā")
    assert not result["results"][0]["pronunciation_listed"]
    assert result["meta"]["paging_complete"] is False and result["meta"]["partial"]
    invoke(6, more, "word", "123")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, PAGE, "search", "   ")
    invoke(2, PAGE, "word", "../test")
    invoke(2, PAGE, "search", "ā", "--page", "2")
    alert = """<h2 class="text-secondary alert">We couldn't find that</h2>"""
    empty = (ROOT / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    phrase = "Link to this word"
    assert not invoke(0, empty.replace("zzqxywvv", phrase), "search", phrase)["results"]
    invoke(6, empty.replace("</html>", '<a title="Link to this word"></a></html>'), "search", "zzqxywvv")
    invoke(6, empty.replace("</html>", "<section class='word-def'></section></html>"), "search", "zzqxywvv")
    original = empty.replace("zzqxywvv", "Te Maunga–nui")
    with patch.object(cli, "read_page", side_effect=[original, cli.nzfetch.FetchError("timeout")]):
        assert cli.lookup(["search", "Te Maunga–nui"])["error"]["code"] == 5
    inverted = PAGE.replace("<title>ā", "<title>Maunga–nui, Te").replace(">ā\n", ">Māunga-nui, Te\n")
    with patch.object(cli, "read_page", side_effect=[original, inverted]) as fetch:
        answer = cli.lookup(["search", "Te Maunga–nui", "--meanings"])
    assert answer["results"][0]["headword"] == "Māunga-nui, Te" and answer["results"][0]["senses"]
    assert answer["meta"]["original_search_url"] == fetch.call_args_list[0].args[0]
    assert answer["meta"]["source_url"] == fetch.call_args_list[1].args[0]
    assert answer["meta"]["source_url"].endswith("Maunga%E2%80%93nui%2C+Te")
    with patch.object(cli, "read_page", side_effect=[original, inverted]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["search", "Te Maunga–nui", "--meanings"]) == 0
    assert all(answer["meta"][key] in out.getvalue() for key in ("source_url", "original_search_url"))
    quoted = original.replace("Te Maunga–nui", "‘Te Maunga–nui’")
    with patch.object(cli, "read_page", side_effect=[quoted, inverted]):
        assert cli.lookup(["search", "‘Te Maunga–nui’"])["results"][0]["headword"] == "Māunga-nui, Te"
    with patch.object(cli, "read_page", side_effect=[original, inverted.replace("Māunga-nui", "Other").replace(
            "</html>", PAGE[PAGE.index("<section"):].replace("123", "456").replace("2.</strong>", "4.</strong>"))]):
        assert cli.lookup(["search", "Te Maunga–nui"])["error"]["code"] == 6
    with patch.object(cli, "read_page", side_effect=[original, inverted.replace("Māunga-nui", "Other")]):
        assert cli.lookup(["search", "Te Maunga–nui"])["meta"]["total"] == 0
    with patch.object(cli, "read_page", side_effect=[original, empty]):
        assert cli.lookup(["search", "Te Maunga–nui"])["error"]["code"] == 6
    assert cli.plain("‘Māunga–nui’") == cli.plain("Maunga-nui")
    for html in (empty.replace("</section>", "</section><p>Search unavailable</p>"),
                 empty.replace(alert, "<template>" + alert + "</template>"),
                 empty.replace('<div class="content">', '<div hidden>'),
                 empty.replace("</html>", '<a rel="prev next">More</a></html>')):
        invoke(6, html, "search", "zzqxywvv")
    data = invoke(0, empty, "search", "zzqxywvv")
    for target in ("/", "/search", "/search?keywords=other", "/search?keywords=zzqxywvv&keywords="):
        invoke(6, empty, "search", "zzqxywvv", final=cli.SITE + target)
    assert data["results"] == [] and "No entries listed" in data["meta"]["warning"]
    with patch.object(cli, "read_page", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["search", "zzqxywvv"]) == 0 and "No entries listed" in out.getvalue()
    invoke(6, empty.replace("Here are some tips", "Unexpected reply"), "search", "zzqxywvv")
    invoke(6, empty.replace("</section>", "Maintenance</section>"), "search", "zzqxywvv")
    for bad in ("<!--" + alert + "-->", alert + "Unavailable", alert + "<a rel='next'>Next</a>", "Maintenance"):
        invoke(6, empty.replace(alert, bad), "search", "zzqxywvv")
    invoke(6, PAGE.replace("word-def", "changed"), "search", "ā")
    invoke(6, PAGE, "word", "234")
    invoke(6, PAGE, "search", "another")
    invoke(6, "", "word", "123")
    for old, new in (("flex-1 detail", "changed"), ("2.</strong>", "3.</strong>"),
                     ("word-audio-123", "word-audio-2"), ("</html>", ""), ("Te Aka", "Changed")):
        invoke(6, PAGE.replace(old, new), "word", "123")
    invoke(6, PAGE.replace("</html>", PAGE[PAGE.index("<section"):]), "search", "ā")
    invoke(4, cli.nzfetch.Blocked("403"), "word", "123")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "word", "123")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "word", "123")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] Te Aka senses, macrons, first-page limits and failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
