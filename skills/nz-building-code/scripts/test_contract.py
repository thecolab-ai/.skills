#!/usr/bin/env python3
"""Check clause discovery, document dates and version boundaries."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX, DETAIL = FIX["index"], FIX["detail"]


def check(args, replies, code=0, redirect=""):
    replies_iter = iter(replies)

    def fetch(url, **kwargs):
        reply = next(replies_iter)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", url + redirect

    out = io.StringIO()
    with patch.object(cli, "CODES", {"H1", "F9"}), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.INDEX)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    assert meta["returned"] + meta.get("skipped_count", 0) == meta["total"]
    return data


def check_fixtures():
    check(["documents", "h1"], [INDEX, DETAIL.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>')], 6)
    check(["documents", "h1"], [INDEX, DETAIL.replace("</html>", '<link rel="next-door" href="?start=10"></html>')], 0)
    check(["clauses"], [INDEX], redirect="/")
    check(["clauses"], [INDEX], 6, redirect="/archive")
    assert len(cli.CODES) == 41
    assert check(["clauses"], [INDEX])["meta"]["total"] == 2
    pool = check(["clauses", "POOLS"], [INDEX])
    assert pool["results"][0]["clause"] == "F9" and "latest_data" not in pool["meta"]
    for query in ("Clāuse “F–9”", "F9 – Restricting access"):
        assert check(["clauses", query], [INDEX])["results"] == pool["results"]
    broken = INDEX.replace('/building-code-compliance/f-safety-of-users/pool-safety', 'https://example.invalid')
    part = check(["clauses"], [broken])
    assert part["meta"]["skipped_count"] == 1 and part["meta"]["skipped"][0]["clause"] == "F9"
    assert [r["clause"] for r in part["results"]] == ["H1"]
    for query in ("H1", "energy"):
        filtered = check(["clauses", query], [broken])["meta"]
        assert filtered["total"] == 1 and filtered["index_issue_count"] == 1
    check(["documents", "F9"], [broken], 6)
    missing = INDEX.replace(">f9<", "><")
    part = check(["clauses"], [missing])
    assert part["meta"]["skipped_count"] == 1 and part["meta"]["skipped"][0]["title"].startswith("Restricting")
    assert part["meta"]["index_issues"] == [{"clause": "F9", "missing": ["number"]}]
    check(["documents", "F9"], [missing], 6)
    docs = ["documents", "h1"]
    summary = pool["results"][0]["summary"]
    for new in ("", "<del>" + summary + "</del>"):
        damaged = INDEX.replace(summary, new)
        for args in (["clauses"], ["clauses", "pools"], docs):
            answer = check(args, [damaged, DETAIL])
            meta = answer["meta"]
            assert meta["partial"] and meta["index_issues"] == [{"clause": "F9", "missing": ["summary"]}]
            if args == docs:
                assert meta["returned"] == 2 and not meta["skipped"]
            else:
                assert answer["results"][0]["summary"] is None
                assert answer["results"][0]["title"] == pool["results"][0]["title"]
        error = check(["clauses", "young children"], [damaged], 2)
        assert "readable" in error["message"] and "F9" in error["message"]
    previous = DETAIL.replace("</html>", "<h3>Previous versions</h3><li>older</li></html>")
    result = check(docs, [INDEX, previous])
    assert result["meta"]["latest_data"] == "2025-11-27"
    assert result["meta"]["version_history_url"].endswith("acceptable-solutions-and-verification-methods")
    first, last = result["results"]
    assert first["title"] == "H1/AS1 6th edition" and last["effective_on"] == "2025-07-28"
    assert first["pdf_size"] == "1.5 MB"
    link = FIX["h1_link"]
    linked = check(["documents", "“Clause H–1”"], [INDEX, link + DETAIL])
    assert linked["meta"]["legislation_url"].endswith("#DLM165403")
    clause = FIX["referral"]
    history, refs, skipped = cli.documents(clause, "A1")
    assert history is None and not skipped and refs[0]["legislation_url"].endswith("#DLM6632400")
    assert refs[0]["pdf_url"] is None and refs[0]["effective_on"] is None
    with patch.object(cli, "CODES", {"F9", "A1"}), patch.object(
            cli, "fetch", side_effect=[INDEX.replace(">h1<", ">a1<"), clause]):
        answer = cli.run(["documents", "A1"])
    assert answer["results"] == refs and answer["meta"]["section"] == "Building Code clause"
    assert "latest_data" not in answer["meta"] and answer["meta"]["version_history_url"] is None
    for bad in (clause.replace("Read Clause A1", "Read Clause A2"), clause.replace("govt.nz", "example.org"),
                clause.replace("<a href", "<!-- <a href").replace("</a>", "</a> -->"),
                clause.replace("</html>", "Current version</html>")):
        try:
            cli.documents(bad, "A1")
        except ValueError:
            pass
        else:
            raise AssertionError("Unverified clause referral")
    for old, new in (("27 November 2025", "TBC"), ("2025", "2999"), ("title-text", "name"),
                     ("Effective on", "Expires on"), (".pdf", ".html")):
        partial = check(docs, [INDEX, DETAIL.replace(old, new, 1)])
        meta = partial["meta"]
        assert partial["results"] == [last] and meta["latest_data"] == "2025-07-28"
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
        assert meta["skipped"][0]["position"] == 1
        if old != "title-text":
            assert meta["skipped"][0]["title"] == first["title"]
    upper = check(docs, [INDEX, DETAIL.replace(".pdf", ".PDF", 1)])
    assert upper["results"][0]["pdf_url"].endswith(".PDF") and not upper["meta"]["partial"]
    check(docs, [INDEX, DETAIL.replace("Effective on", "Expires on")], 6)
    tip = DETAIL.replace("<!-- END", '<div class="tip-box richtext"><p>test</p></div><!-- END')
    assert check(docs, [INDEX, tip])["results"] == [first, last]
    check(docs, [INDEX, tip.replace("<p>test</p>", '<a href="x.pdf">x</a>')], 6)
    replacement = FIX["replacement"]
    _, (as2, as1), skipped = cli.documents(replacement, "E3")
    assert not skipped and as2["replacement_pages"] == []
    assert as1["effective_on"] == "2020-11-05" and len(as1["replacement_pages"]) == 1
    extra, = as1["replacement_pages"]
    assert extra["pdf_url"].endswith("e3-internal-moisture-2nd-edition-amendment7-rp.pdf")
    assert extra["title"] == "E3/AS1 2nd edition, amendment 7 replacement pages"
    assert extra["effective_on"] is None
    assert extra["pdf_size"] == "884 KB"
    for old, new in (("-rp.pdf", "-rp.html"), ("-rp.pdf", ".pdf"), ("replacement pages", "old versions"),
                     ("<ul> <li>", "<ul> <li><del>")):
        modified = replacement.replace(old, new)
        _, kept, skipped = cli.documents(modified, "E3")
        assert kept == [as2] and len(skipped) == 1 and skipped[0]["title"] == as1["title"]
    try:
        cli.documents(replacement.replace("</ul> </li>", "</li>"), "E3")
    except ValueError:
        pass
    else:
        raise AssertionError("Unbalanced document lists accepted")
    check(["clauses", "H12"], [INDEX], 2)
    check(["clauses", "unmatched term"], [INDEX], 2)
    check(["documents", "Z1"], [], 2)
    check(["documents"], [], 2)
    check(["clauses", "--page", "2"], [], 2)
    for a, b in (("Current version", "Earlier version"), ("H1 Energy", "F9 Energy"),
                 ("</html>", ""), ("END layout-col", "end"),
                 ("Version history", "Other")):
        check(docs, [INDEX, DETAIL.replace(a, b, 1)], 6)
    for page in ("", INDEX.replace("f9", "h1"), INDEX.split("<a")[0] + "</html>"):
        check(docs, [page], 6)
    check(docs, [cli.nzfetch.Blocked("blocked")], 4)
    check(docs, [INDEX, cli.nzfetch.FetchError("unavailable")], 5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert check(docs, [limited], 4)["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("clause index, current versions, dates, source failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
