#!/usr/bin/env python3
"""Verify guide navigation, exemption text and missing sections."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX, CHAPTER, DETAIL = FIX["index"], FIX["chapter"], FIX["detail"]


def check(replies, code=0, args=("7.1",), redirect=""):
    replies_iter = iter(replies)

    def fetch(url, **kwargs):
        reply = next(replies_iter)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", url + redirect

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.INDEX)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] == meta["total"]
    return data


def check_fixtures():
    check([INDEX, CHAPTER, DETAIL.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>')], 6)
    check([INDEX, CHAPTER, DETAIL.replace("</html>", '<link rel="next-door" href="?start=10"></html>')], 0)
    check([INDEX], args=[], redirect="/")
    check([INDEX], 6, args=[], redirect="/archive")
    index = check([INDEX], args=[])
    assert index["meta"]["latest_data"] == "2026-01-15" and index["meta"]["total"] == 15
    parts = check([INDEX, CHAPTER], args=["7"])
    assert [r["section"] for r in parts["results"]] == ["7.1", "7.2"]
    table = FIX["table"]
    chapter = CHAPTER.replace("<nav", table + "<nav")
    parts = check([INDEX, chapter], args=["Chāpter–7"])
    decks, bridges = [r["chapter_table"] for r in parts["results"]]
    assert decks["exemption"] == "24" and decks["professional_required"] == "No"
    assert "Practitioner or Chartered" in decks["advice_provider"]
    assert bridges["exemption"] == "47" and bridges["professional_required"] == "Yes"
    short_table = ("<table><tr><th>Description</th><th>Exemption</th><th>Professional</th></tr>"
                   "<tr><td>15.1</td><td>Utilities</td><td>29</td><td>Industry professional</td></tr></table>")
    utility = [{"section": "15.1"}]
    cli.chapter_table(short_table, utility, [])
    assert utility[0]["chapter_table"]["professional"] == "Industry professional"
    assert "professional_required" not in utility[0]["chapter_table"]
    bad = INDEX.replace("1-general-alterations", "broken")
    index = check([bad], args=[])
    assert index["meta"]["partial"] and index["meta"]["skipped"][0]["chapter"] == "1"
    assert index["meta"]["returned"] == 14
    check([bad], 6, ["1"])
    bad_link = CHAPTER.replace("7-2-short-span", "broken")
    subset = check([bad, bad_link], args=["7"])
    assert subset["meta"]["skipped_count"] == 2 and subset["meta"]["skipped"][1]["section"] == "7.2"
    assert [r["section"] for r in subset["results"]] == ["7.1"]
    check([INDEX, bad_link], 6, ["7.2"])
    bad_table = chapter.replace("<td>47</td>", "<td></td>")
    subset = check([INDEX, bad_table], args=["7"])
    assert subset["meta"]["skipped_count"] == 1 and subset["meta"]["skipped"][0]["section"] == "7.2"
    assert subset["results"][0]["chapter_table"] == decks and "chapter_table" not in subset["results"][1]
    duplicate = chapter.replace("</tbody>", "<tr><td>7.1</td><td>Conflict</td></tr></tbody>")
    subset = check([INDEX, duplicate], args=["“7”"])
    assert subset["meta"]["skipped_count"] == 1 and "chapter_table" not in subset["results"][0]
    assert subset["results"][1]["chapter_table"] == bridges
    with patch.object(cli, "fetch", side_effect=[INDEX, chapter, DETAIL]), redirect_stdout(io.StringIO()) as output:
        assert cli.main(["7.1"]) == 0
    assert "Exemption 24" in output.getvalue() and "legally required? No" in output.getvalue()
    # An unreadable optional overview must not hide verified links or section wording.
    for changed in (chapter.replace("<th>Exemption", "<th>Other"), chapter.replace("</table>", "")):
        for args, pages in ((["7"], [INDEX, changed]), (["7.1"], [INDEX, changed, DETAIL])):
            result = check(pages, args=args)
            assert result["meta"]["partial"] and result["meta"]["skipped"][0]["source"] == "chapter_table"
            assert not result["meta"].get("chapter_table") and all("chapter_table" not in r for r in result["results"])
            assert result["results"] == check([INDEX, CHAPTER, DETAIL], args=args)["results"]
    mismatch = check([INDEX, chapter.replace(">24<", ">24A<"), DETAIL.replace("Exemption 24", "Exemption24")],
                     args=["Guide section “7.1”"])
    assert mismatch["meta"]["chapter_table"]["exemption"] == "24A"
    assert mismatch["meta"]["section_exemption"] == "24" and "disagree" in mismatch["meta"]["table_note"]
    assert mismatch["results"][1]["paragraphs"][1].startswith("Exemption24.")
    with patch.object(cli, "run", return_value=mismatch), redirect_stdout(io.StringIO()) as output:
        assert cli.main(["7.1"]) == 0
    assert mismatch["meta"]["chapter_url"] in output.getvalue().split()
    barrier = cli.guidance(FIX["barrier"], "5.2")
    assert barrier[1]["paragraphs"][-1] == "Condition." and barrier[2]["heading"] == "Highlighted note"
    assert barrier[2]["paragraphs"] == ["Regulations Note text", "First date", "Second date", "More information"]
    assert barrier[-1]["paragraphs"] == ["New"]
    # Some sections omit the explanation heading. Keep any callout separate from the law.
    before, tail = DETAIL.split("<h2>How it works</h2>")
    short = before + "<h2>What is exempt</h2>" + tail.split("<h2>What is exempt</h2>")[1]
    styled = short.replace("7.1 Decks", "2.5 Decks").replace(
        "<h2>What the law says</h2>", '<p><span style="font-size: 36px;">What the law says</span></p>')
    assert len(cli.guidance(styled, "2.5")) == 4
    for section in ("2.8", "4.2", "4.4", "6.2"):
        page = short.replace("7.1 Decks", section + " Decks")
        page = page.replace("<h2>What is exempt", '<p class="building-highlight-note-blue">Note</p><h2>What is exempt')
        note = cli.guidance(page, section)[2]
        assert note == {"heading": "Highlighted note", "paragraphs": ["Note"]}
    check([INDEX, CHAPTER, short], 6)
    smaller = DETAIL.replace("<h2>What needs consent</h2>", "<h3>What needs consent</h3>")
    assert check([INDEX, CHAPTER, smaller])["results"][-1]["heading"] == "What needs consent"
    bladder = DETAIL.replace("7.1 Decks", "11.3 Bladders").replace(
        "<h3>Schedule 1 of the Building Act 2004</h3>", "").replace(
        "Exemption 24.", "Exemption 23A. Flexible water storage bladders")
    assert cli.guidance(bladder, "11.3")[1]["paragraphs"][0].startswith("Exemption 23A")
    check([INDEX, CHAPTER, bladder.replace("11.3 Bladders", "7.1 Decks")], 6)
    path = "/assets/Uploads/projects-and-consents/schedule-1/diagram.png"
    pictured = DETAIL.replace("<h2>How it works</h2>", f'<h2>How it works</h2><p><img alt="" src="{path}"></p>')
    how = check([INDEX, CHAPTER, pictured])["results"][2]
    assert how["diagram_urls"] == [cli.SITE + path] and "barrier" in how["paragraphs"][0]
    check([INDEX, CHAPTER, pictured.replace(path, "//example.invalid/image")], 6)
    for token in ("building-highlight-note-blue", "</div><h2>What is exempt", "What needs consent"):
        try:
            cli.guidance(FIX["barrier"].replace(token, ""), "5.2")
        except ValueError:
            pass
        else:
            raise AssertionError("Incomplete barrier guidance accepted")
    opening = DETAIL.replace("<h2>What the law", "<p>Example limit</p><h2>What the law")
    data = check([INDEX, CHAPTER, opening])
    assert data["meta"]["latest_data"] == "2025-09-09"
    assert data["meta"]["source_url"] == parts["results"][0]["url"]
    intro, law, notes, yes, no = data["results"]
    assert intro["paragraphs"][-1] == "Example limit"
    assert law["paragraphs"][1].startswith("Exemption 24.") and "1.5 metres" in law["paragraphs"][2]
    assert "barrier" in notes["paragraphs"][0]
    assert yes["heading"] == "What is exempt" and no["heading"] == "What needs consent"
    rich = DETAIL.replace(
        "<h2>How it works</h2>",
        '<h2>How it works</h2><p>&nbsp;</p><div class="building-highlight-note-blue"><p>Callout note.</p></div>'
        '<table><thead><tr><th><strong>Col A</strong></th><th>Col B</th></tr></thead>'
        '<tbody><tr><td width="80">39</td><td>Signs</td></tr></tbody></table>',
    )
    rich_data = check([INDEX, CHAPTER, rich])
    how_paras = rich_data["results"][2]["paragraphs"]
    assert "Callout note." in how_paras and "Col A | Col B" in how_paras and "39 | Signs" in how_paras
    for a, b in (("Exemption 24", "Other"), ("<h1>7.1", "<h1>7.2"), ("</section>", ""),
                 ("What needs consent", "Other"), ("<ol>", "<table>"), ("</html>", "")):
        check([INDEX, CHAPTER, DETAIL.replace(a, b, 1)], 6)
    check([INDEX.replace("/7-platforms-", "/8-platforms-")], 6)
    check([INDEX, CHAPTER.replace("7.2 ", "7.3 ")], 6)
    check([INDEX, CHAPTER.replace("2025", "2999")], 6)
    check([INDEX, CHAPTER], 2, ["7.3"])
    check([], 2, ["24"])
    check([], 2, ["7", "--page", "2"])
    check([""], 6)
    check([cli.nzfetch.Blocked("blocked")], 4)
    check([INDEX, cli.nzfetch.FetchError("unavailable")], 5)
    assert check([cli.nzfetch.RateLimited("429", retry_after="45")], 4)["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("Schedule 1 index, dates, exemption sections and errors")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
