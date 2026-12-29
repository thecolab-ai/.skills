#!/usr/bin/env python3
"""Check directory completeness, degradation and JSON failures offline."""
import json
from unittest.mock import patch
import cli
from smoke_test import HTML, XML, NOW, ROOT, check
from contract_test import audit_skill


def query(*args, html=HTML, xml=XML, code=0, final=None):
    replies = iter((html, xml))

    def response(url, **kwargs):
        value = next(replies)
        if isinstance(value, Exception):
            raise value
        return value.encode(), "text/html", (final or url) if url == cli.INDEX else url

    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=response):
        clock.now.return_value = NOW
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == "Braziers"
    if code:
        assert data["results"] == []
    return data


def cases():
    check()
    query(code=6, final=cli.INDEX + "archive/")
    query(final=cli.INDEX.rstrip("/"))
    data = query("--search", "LANE", "--bedrooms", "2")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["meta"]["latest_data"] == "2026-12-22T13:00:00+00:00"
    assert query("--search", "baz901")["results"][0]["advertised"] == "$200"
    page = HTML.replace("1 Example Lane", "6-510 Example Lane, St. Albans")
    for term in ("St Albans", "6/510 Example", "“BĀZ–900”", "BAZ 900"):
        result = query("--search", term, html=page)
        assert [r["reference"] for r in result["results"]] == ["BAZ900"], term
        assert result["results"][0]["address"] == "6-510 Example Lane, St. Albans"
    query("--search", "6/511 Example", html=page, code=2)
    # Keep literal substring searches and avoid expanding "St." to "Street".
    streets = page.replace("2 Example Lane", "2 Example Street")
    for term in ("t. Albans", ". Albāns", "St.", "6/510 Example Lane, St."):
        hits = query("--search", term, html=streets)["results"]
        assert [r["reference"] for r in hits] == ["BAZ900"], term
    query("--search", "“–”", code=2)
    for args in (("--search", " "), ("--search", "unknown"), ("--bedrooms", "-2"),
                 ("--bedrooms", "9"), ("--page", "0")):
        query(*args, code=2)
    for old, new in (('data-max="1"', 'data-max="2"'), ("</html>", ""), ("baz901", "baz900"),
                     ('properties="2"', 'properties="3"'), ("</html>", '<a rel="next"></a></html>')):
        query(html=HTML.replace(old, new), code=6)
    for old, new in (("$500", "<s>$500</s>"), ("$500", "$5,00"), ("$500", "$500 pw"),
                     ("For Rent", "Let"), ("listing-address", "location"),
                     ('class="price"', 'class="price" hidden'), ("$500", "<template>$500</template>")):
        html = HTML.replace(old, new, 1)
        m = query(html=html)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "BAZ900" in m["skipped"][0]
        query("--search", "Unit", html=html, code=6)
    first = HTML[HTML.index("<article"):HTML.index("</article>") + len("</article>")]
    for tag in ("template", "div hidden", 'div style="display:none"', "del", 'section aria-hidden="true"'):
        page = HTML.replace(first, f"<{tag}>{first}</{tag.split()[0]}>")
        data = query(html=page)
        assert [row["reference"] for row in data["results"]] == ["BAZ901"], tag
        assert data["meta"]["partial"] and "BAZ900" in data["meta"]["skipped"][0]
    missing = HTML.replace("Bedrooms", "Beds", 1)
    assert query(html=missing)["results"][0]["bedrooms"] is None
    query("--bedrooms", "2", html=missing, code=6)
    for stamp in ("2024", "2099", "bad"):
        data = query(xml=XML.replace("2026", stamp, 1))
        assert data["meta"]["partial"] and "BAZ901" in data["meta"]["warnings"][0]
        assert bool(data["results"][1]["page_modified"]) == (stamp == "2024")
    for extra in ('<link rel = "alternate NEXT" href="?p=2"></html>', '<a rel=next href="?p=2"></a></html>'):
        query(html=HTML.replace("</html>", extra), code=6)
    query(html="", code=6)
    query(xml=XML[:-15], code=6)
    query(html=cli.nzfetch.Blocked("403"), code=4)
    query(xml=cli.nzfetch.FetchError("timeout"), code=5)
    limited = query(html=cli.nzfetch.RateLimited("429", retry_after="60"), code=4)
    assert limited["error"]["retry_after"] == "60"


def check_empty():
    import re
    zero = HTML.replace('data-total-properties="2"', 'data-total-properties="0"').replace(">2<", ">0<").replace(">1<", ">0<")
    empty = re.sub("<article .*?</article>", "", zero, flags=re.S)
    import io
    from contextlib import redirect_stdout
    data = query("--search", "Lane", html=empty, xml=AssertionError("unexpected sitemap request"))
    assert data["results"] == [] and data["meta"]["total"] == 0
    with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No rentals listed" in out.getvalue()
    for extra in ("<p>Service unavailable</p>", '<a href="/property/example-baz900/">Unit</a>'):
        query(html=empty.replace("</html>", extra + "</html>"), code=6)
    query(html=empty.replace(">0<", ">1<", 1), code=6)
    query(html=zero, code=6)
    query(html=empty.replace("</html>", "<a rel='next'>Next</a></html>"), code=6)


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    cases()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
