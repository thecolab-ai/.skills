#!/usr/bin/env python3
"""Offline adjudication listing and numbered document tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, A, B, PAGE, fixture
from contract_test import audit_skill


def invoke(code=0, query="latest", replies=(PAGE,)):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=replies), redirect_stdout(out):
        assert cli.main([query, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def checks():
    fixture()
    assert invoke()["meta"]["returned"] == 2
    assert invoke(query=" “Lātest” ")["meta"]["returned"] == 2
    for marker in ("div_block-29-580", "repeater-div-wrap"):
        changed = PAGE.replace(marker, "other", 1)
        assert invoke(replies=[changed])["meta"]["skipped"] == ["Unverified listing 1"]
    assert A["url"] in invoke(replies=[PAGE.replace(A["date"], "TBC")])["meta"]["skipped"][0]
    card = SAMPLE["card"].format(**A)
    changed = card.replace("<div ", "<section ").replace("</div>", "</section>")
    mixed = invoke(replies=[PAGE.replace(card, changed)])
    assert mixed["meta"]["total"] == 2 and mixed["meta"]["skipped"] == ["Unverified listing 1"]
    assert mixed["results"][0]["url"] == B["url"]
    doc = invoke(replies=[PAGE.replace(card, "<!--" + card + "-->")])
    assert doc["meta"]["total"] == 1 and doc["results"][0]["url"] == B["url"]
    invoke(6, replies=[PAGE.replace(card, "<!--" + card)])
    for start, end in (("<div hidden>", "</div>"), ("<del>", "</del>"),
                       ('<section style="display: none">', "</section>"),
                       ('<div aria-hidden="true"><div>', "</div></div>")):
        for record, keep in ((A, B), (B, A)):
            wrapped = SAMPLE["card"].format(**record)
            doc = invoke(replies=[PAGE.replace(wrapped, start + wrapped + end)])
            assert [r["url"] for r in doc["results"]] == [keep["url"]]
            assert doc["meta"]["skipped_count"] == 1 and doc["meta"]["total"] == 2
    for bad in ("", "yesterday", "../42", "0"):
        invoke(2, bad, ())
    for page in ("", PAGE[:-8], PAGE.replace("Next", "Older"), PAGE.replace("Page 1", "Page 2"),
                 PAGE.replace(B["url"], A["url"])):
        invoke(6, replies=[page])
    for key, value in ((A["date"], "TBC"), (A["date"], "02-Feb-2099"), ("Example", "�"),
                       ("<div class", "<div hidden class"), ("span-43", "span-33")):
        m = invoke(replies=[PAGE.replace(key, value, 1)])["meta"]
        assert m["partial"] and m["returned"] == m["skipped_count"] == 1
    namespace = cli.ET.fromstring(SAMPLE["index"]).tag[1:].split("}")[0]
    maps = [SAMPLE["index"]] + [
        f'<urlset xmlns="{namespace}"><url><loc>{r["url"]}</loc></url></urlset>'
        for r in (A, B)]
    a, b = [SAMPLE["document"].format(**r) for r in (A, B)]
    for number, path in (("1510", "1010-andrew-robertson"), ("1533", "1559"), ("1692", "complainant-65")):
        url = cli.PREFIX + path
        index = [maps[0], maps[1].replace(A["url"], url), maps[2]]
        page = SAMPLE["document"].format(**dict(A, url=url, number=number))
        assert invoke(0, number, index + [page])["results"][0]["number"] == number
        assert invoke(6, number, index + [page.replace(">" + number + "<", ">999<")])["meta"]["skipped_count"] == 1
        invoke(2, number, maps)
    for link in ("", cli.PREFIX + "1550-bad?path"):
        index = [maps[0], maps[1].replace(A["url"], link), maps[2]]
        doc = invoke(0, "1550", index + [b])
        assert doc["meta"]["skipped_count"] == 1 and "sitemap1" in doc["meta"]["skipped"][0]
        assert doc["results"][0]["url"] == B["url"]
        invoke(6, "1234", index)
    empty = maps[1].split("<url>")[0] + "</urlset>"
    invoke(6, "1550", [maps[0], empty, empty])
    mixed = invoke(0, "1550", [maps[0], maps[1], empty, a])
    assert [r["url"] for r in mixed["results"]] == [A["url"]]
    assert not mixed["meta"]["paging_complete"] and "document-sitemap2.xml" in mixed["meta"]["note"]
    invoke(6, "1234", [maps[0], maps[1], empty])
    invoke(6, "1234", [maps[0], maps[1], maps[2].replace("/document/", "/events/")])
    for final in (cli.INDEX, cli.BASE + "/sitemap_index.xml"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(maps[0].encode(), "", final)):
            assert cli.fetch(cli.INDEX) == maps[0]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.INDEX)):
        assert cli.lookup(["latest"])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.LATEST + "?_pagination=2")):
        assert cli.lookup(["latest"])["error"]["code"] == 6
    blank = SAMPLE["page"].format(cards="")
    invoke(6, replies=[blank])
    blank = blank.split("<nav>")[0] + "</html>"
    invoke(6, replies=[blank])
    invoke(6, replies=[blank.replace("</html>", "Unable to load</html>")])
    invoke(6, replies=[PAGE.replace("div_block-29-580", "other")])
    doc = invoke(0, "1550", maps + [a, b])
    assert doc["meta"]["paging_complete"] and doc["meta"]["latest_data"] == "2012-09-06"
    assert doc["results"][0]["url"] != doc["results"][1]["url"]
    for bad in (a.replace('<div id=', '<section hidden><div id=').replace("</main>", "</main></section>"),
                a.replace(">1550<", ">1510<"), a.replace("Example", "Changed", 1), a[:-8], b,
                a.replace("Adjudication", "<!--Adjudication").replace("<article", "--><article")):
        m = invoke(0, "1550", maps + [bad, b])["meta"]
        assert m["returned"] == m["skipped_count"] == 1
    missing = cli.nzfetch.FetchError("HTTP 404")
    for responses, lost in (([a, missing], B), ([missing, b], A)):
        m = invoke(0, "1550", maps + responses)["meta"]
        assert m["returned"] == m["skipped_count"] == 1 and m["partial"] and lost["url"] in m["skipped"][0]
    invoke(5, "1550", maps + [missing, missing])
    damaged = [maps[0], maps[1].replace(A["url"], ""), maps[2]]
    failure = invoke(5, "1550", damaged + [missing])["meta"]
    assert failure["total"] == failure["skipped_count"] == 2
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert invoke(4, "1550", maps + [limited])["error"]["retry_after"] == "20"
    m = invoke(0, "1550", maps + [a, limited])["meta"]
    assert m["returned"] == m["skipped_count"] == 1 and B["url"] in m["skipped"][0]
    invoke(2, "1550", [maps[0], maps[1].replace(A["url"], cli.PREFIX + "1550"),
                       maps[2].replace(B["url"], cli.PREFIX + "1550")])
    invoke(2, "1234", maps)
    invoke(6, "1550", [maps[0].replace("sitemap2", "sitemap3")])
    invoke(6, "1550", maps[:2] + [maps[2][:-5]])
    invoke(6, "1550", maps + ["", ""])
    invoke(4, replies=[cli.nzfetch.Blocked("403")])
    invoke(5, "1550", maps[:2] + [cli.nzfetch.FetchError("timeout")])
    assert invoke(4, replies=[cli.nzfetch.RateLimited("429", retry_after="20")])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
