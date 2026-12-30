#!/usr/bin/env python3
"""Offline HDC index checks."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
BODY = (SKILL / "tests/fixtures/index.html").read_text(encoding="utf-8")
ARGS = ["2026", "--occupation", "Midwife", "--right", "4(1)", "--page", "2"]


def read(body=BODY, args=ARGS):
    with patch.object(cli, "fetch_search", side_effect=[body]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        return cli.run([*args, "--json"])


def fixtures():
    out = read()
    row, = out["results"]
    assert row["listed_date"] == "2026-09-03" and row["title"] == "Example & test"
    assert row["providers"] is None and row["rights"] == ["4(1)", "4(2)"]
    info = out["meta"]
    assert "filter-rights=4-1&page=2" in info["source_url"]
    assert info["filters"]["occupations"] == "Midwife"
    assert info["total"] == 13 and info["partial"] and info["paging_complete"]
    assert info["latest_data"] == row["listed_date"] and info["next_page"] is None


def filter_spellings():
    for bad in ("4-1-", "4--1", "Right –4(1)"):
        assert read(args=[*ARGS[:4], bad, *ARGS[5:]]).get("error", {}).get("code") == 2
    for right in ("Right 4(1)", "4–1", "4 (1)"):
        out = read(args=["2026", "--occupation", " ‘MīdwiFe’ ", "--right", right, "--page", "2"])
        assert out["results"] and out["results"][0]["occupations"] == ["Midwife"]
        assert "filter-occupations=midwife&filter-rights=4-1" in out["meta"]["source_url"]
    body = BODY.replace('value="">All', 'value="health-nz-te-whatu-ora" selected>Health NZ - Te Whatu Ora')
    body = body.replace('<div class="o-tile__body">', """
        <div class="o-tile__body"><div class="o-tile__categories">
        <span class="o-tile__category-name">Group providers</span>
        <span class="o-tile__category">Health NZ – Te Whatu Ora</span></div>""")
    out = read(body, [*ARGS, "--provider", "“Health NZ – Te Whātu Ora”"])
    assert out["results"][0]["providers"] == ["Health NZ – Te Whatu Ora"]
    assert out["meta"]["filters"]["group-providers"] == "Health NZ - Te Whatu Ora"
    assert read(body.replace("NZ –", "Board –"), [*ARGS, "--provider", "Health NZ - Te Whatu Ora"])["error"]["code"] == 6


def later_publication():
    body = BODY.replace("2026", "2024").replace("03 Sept 2024", "21 Jan 2025")
    out = read(body, ["2024", *ARGS[1:]])
    assert out["results"] and out["results"][0]["listed_date"] == "2025-01-21"
    assert out["meta"]["filters"]["year"] == "2024"
    assert out["meta"]["latest_data"] == "2025-01-21"


def missing_page():
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert read(missing, ["2026", "--page", "99"])["error"]["type"] == "invalid_input"
    assert read(missing, ["2026"])["error"]["type"] == "upstream_unavailable"
    missing.retry_after = "30"
    assert read(missing)["error"]["retry_after"] == "30"


def hostile():
    assert read(BODY.replace(">2026</option>", ">2026)</option>"))["error"]["code"] == 6
    for extra in ("href='' ", 'href="" ', 'data-note='):
        invalid = BODY.replace('href=', extra + 'href=')
        assert read(invalid).get("error", {}).get("code") == 6
    label = "Senior Medical Office (SMO)"
    body = BODY.replace("Midwife", label).replace("midwife", "senior-medical-office-smo")
    out = read(body, [*ARGS[:2], label, *ARGS[3:]])
    assert out["results"] and out["results"][0]["occupations"] == [label]
    assert "filter-occupations=senior-medical-office-smo" in out["meta"]["source_url"]
    start, end = BODY.index("<a "), BODY.index("</a>") + 4
    cards = "".join(BODY[start:end].replace("/example/", f"/example-{i}/") for i in range(12))
    first = (BODY[:start] + cards + BODY[end:]).replace("Page 2", "Page 1")
    meta = read(first, ARGS[:-2])["meta"]
    assert meta["next_page"] == 2 and not meta["paging_complete"] and meta["total"] is None
    mixed = read(first.replace("03 Sept", "31 Dec", 1), ARGS[:-2])
    assert len(mixed["results"]) == 11 and mixed["meta"]["partial"]
    assert mixed["meta"]["skipped"] == 1 and mixed["meta"]["skipped_cards"] == [1]
    assert mixed["meta"]["skipped_titles"] == ["Example & test"]
    for marker, expected in [('href="', "Example & test"), ('class="o-tile__heading"', "Card 1")]:
        partial = read(first.replace(marker, "missing", 1), ARGS[:-2])
        assert len(partial["results"]) == 11 and partial["meta"]["skipped_titles"] == [expected]
        assert partial["meta"]["skipped_cards"] == [1] and partial["meta"]["skipped"] == 1
    duplicate = read(BODY[:end] + BODY[start:])
    assert len(duplicate["results"]) == 1 and duplicate["meta"]["skipped_cards"] == [2]
    assert duplicate["meta"]["partial"] and duplicate["meta"]["total"] is None
    empty = BODY[:BODY.index('<div class="c-pagination"')] + "</html>"
    assert read(empty, ARGS[:-2])["error"]["code"] == 6
    for bad in ("", BODY[:-10], BODY.replace("/example/", "/../bad/"), BODY.replace("Sept 2026", "Sept 2025"),
                BODY.replace("</html>", "<link rel = next href='/more'></html>"),
                BODY.replace("03 Sept", "31 Dec"), BODY.replace("2 of 2", "2 of 3"),
                BODY.replace("Rights", "Codes"), BODY.replace("4(1)</span>", "5</span>"),
                BODY.replace("Page 2", "Page 1", 1), BODY[:start] + BODY[end:]):
        result = read(bad)
        assert not result["results"] and result["error"]["code"] == 6
    for args in (["2027"], ["2026", "--page", "0"], [*ARGS, "--provider", "unknown"],
                 ["2026", "--right", "4???1"], ["2026", "--occupation", "wrong"]):
        assert read(args=args)["error"]["code"] == 2
    assert read(BODY.replace(" selected", ""))["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout

    empty = (SKILL / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    args = ["1998", *ARGS[1:-2]]
    assert read(empty, [*args, "--page", "2"])["error"]["code"] == 2
    for bad in (empty.replace("</section>", "Unavailable</section>"),
                empty.replace(">1998</option>", ">1999</option>"),
                empty.replace(">Midwife</option>", ">Nurse</option>"),
                empty.replace("<form ", "<div "),
                empty.replace("</section>", "<script>loadResults()</script></section>"),
                empty.replace("<header>", "Maintenance<header>"),
                empty.replace("</main>", ""), empty.replace("</form>", "Error</form>"),
                empty.replace("</html>", "<link rel='next'></html>"),
                empty.replace("<main", '<div class="c-pagination"></div><main')):
        assert read(bad, args)["error"]["code"] == 6
    assert read(BODY.replace("o-tile o-tile", "changed"))["error"]["code"] == 6
    final = cli.URL.rstrip("/") + "?filter-rights=4-1&filter-occupations=midwife&filter-year=1998&page=1"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)) as fetch:
        for flags in ([], ["--json"]):
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([*args, *flags]) == 0, out.getvalue()
            assert "unverified" in out.getvalue() and "None listed" not in out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["total"] is None
                assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
                assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        for url in (cli.URL, final.replace(cli.PATH.rstrip("/"), "/decisions"),
                    final.replace("filter-occupations=midwife&", ""), final + "&filter-year=2001",
                    final.replace("4-1", "4-2"), final.replace("page=1", "page=2")):
            fetch.return_value = (empty.encode(), "text/html", url)
            assert cli.run(args)["error"]["code"] == 6
        fetch.return_value = (BODY.encode(), "text/html", final.replace("1998", "2026"))
        assert cli.run(ARGS)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    fixtures()
    filter_spellings()
    later_publication()
    missing_page()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
