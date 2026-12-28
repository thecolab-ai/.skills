#!/usr/bin/env python3
"""Check notice sections, publication dates, links and partial results."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture_checks():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    page = sample["start"] + "".join(t["header"] + "".join(t["rows"]) + t["end"]
                                     for t in sample["tables"]) + sample["end"]
    first, second = sample["tables"][0]["rows"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-17T01:00:00+00:00")
        out = cli.lookup(["--json"])
        x, y, z, w = out["results"]
        assert not out["meta"]["partial"] and list(out["meta"]["section_totals"].values()) == [2, 1, 1]
        assert out["meta"]["latest_data"] == "2026-12-16T12:28:23+11:00"
        assert x["published"] == "2026-12-16" and x["notice_url"] == cli.URL + "/2026-17"
        assert y["number"] == "2026-14" and y["published"] == "2026-10-12"
        assert z["title"] == "AAV Audit Update" and z["published"] is None
        assert w["section"] == cli.SECTIONS[2] and w["published"] is None
        assert cli.lookup(["--search", " aSeL "])["results"] == [y]
        assert cli.lookup(["--number", "2020-06"])["results"] == [w]
        assert cli.lookup(["--number", " 2020 – 6 "])["results"] == [w]
        assert cli.lookup(["--number", "2020‑06"])["results"] == [w]
        assert cli.lookup(["--details", "--search", "ASEL"])["error"]["code"] == 2
        notice = ('<html><h1><span>2020-06 - ESCAS Auditing Requirements</span></h1>'
                  '<article><div class="field field--name-body field__item"><p>2 April&nbsp;2020</p>'
                  '<h2>Purpose&nbsp;</h2><p>To clarify <strong>audit</strong> requirements.</p>'
                  '<p>Second paragraph</p></div></article>'
                  '<div class="field--name-body"><p>Footer</p></div></html>')
        args = ["--number", "2020-6", "--details"]
        fetch.side_effect = [page, notice]
        detailed = cli.lookup(args)["results"][0]
        assert detailed["published"] is None and detailed["details"]["published"] == "2020-04-02"
        assert detailed["details"]["purpose_first_paragraph"] == "To clarify audit requirements."
        assert detailed["details"]["source_url"] == w["notice_url"]
        assert fetch.call_args.args == (w["notice_url"],)
        fetch.side_effect = [page, notice.replace("Purpose", "Overview")]
        assert cli.lookup(args)["results"][0]["details"]["purpose_first_paragraph"] is None
        older = notice.replace("<p>2 April&nbsp;2020</p>",
                               '<div id="content"><div><p><strong>\u200b2 April 2020</strong></p></div></div>')
        fetch.side_effect = [page, older]
        assert cli.lookup(args)["results"][0]["details"]["published"] == "2020-04-02"
        for bad in (notice.replace("2020-06", "2020-07"), notice.replace("2020</p>", "2021</p>"),
                    notice.replace("<p>2 April&nbsp;2020</p>", "<h2>Missing date</h2>"),
                    notice.replace("</html>", ""), "<html>Unavailable</html>"):
            fetch.side_effect = [page, bad]
            assert cli.lookup(args)["error"]["code"] == 6
        fetch.side_effect = [page, notice.replace("2020-06", "2026-14").replace("2020</p>", "2026</p>")]
        assert cli.lookup(["--number", "2026-14", "--details"])["error"]["code"] == 6
        fetch.side_effect = [page, cli.nzfetch.FetchError("timeout")]
        failed = cli.lookup(args)
        assert failed["error"]["code"] == 5 and failed["meta"]["returned"] == len(failed["results"]) == 0
        assert failed["meta"]["detail_url"] == w["notice_url"]
        fetch.side_effect = [page, notice.replace("2020-06", "2020-07")]
        failed = cli.lookup(args)
        assert failed["error"]["code"] == 6 and failed["meta"]["returned"] == 0
        for wrapper in ("<strike>{}</strike>", '<span style="visibility:hidden">{}</span>'):
            fetch.side_effect = [page, notice.replace("<strong>audit</strong>", wrapper.format("audit"))]
            assert cli.lookup(args)["results"][0]["details"]["purpose_first_paragraph"] is None
        concealed = notice.replace("<h2>", "<div hidden><h2>").replace("requirements.</p>", "requirements.</p></div>")
        fetch.side_effect = [page, concealed]
        assert cli.lookup(args)["results"][0]["details"]["purpose_first_paragraph"] is None
        fetch.side_effect = None
        fetch.return_value = page.replace("AAV Audit Update", "‘Stock on hand’ 2026–27 “Café”")
        for term in ("'Stock on hand'", "2026-27", '"Cafe"'):
            assert cli.lookup(["--search", term])["results"][0]["title"].startswith("‘Stock")
        fetch.return_value = page
        for args in (["--number", "2020-006"], ["--number", "2024-10"], ["--search", "  "],
                     ["--search", "absent"], ["--search", "asel", "--number", "2026-14"]):
            assert cli.lookup(args)["error"]["code"] == 2
        for old, new in (("<tr>", '<tr hidden="hidden">'), ("16 December", "17 December"),
                         ("2026-17</td>", "2026-12</td>"), ("<a href=", '<a class="hide" href='),
                         ("updated", "<s>updated</s>"), ("updated", "upd&#xfffd;ated"),
                         ("<td>16", "<td>32"), ("2026-17: Publication", "A & B"),
                         ('href="/', 'href="https://invalid.example/')):
            fetch.return_value = page.replace(first, first.replace(old, new))
            changed = cli.lookup([])
            assert changed["results"] == [y, z, w] and changed["meta"]["partial"]
            assert changed["meta"]["skipped"][0]["position"] == 1
        fetch.return_value = page.replace(second, second + first)
        assert cli.lookup([])["meta"]["skipped_count"] == 2
        table = page[page.index("<table"):page.index("</table>") + len("</table>")]
        for wrapper in ("<!--{}-->", "<div hidden>{}</div>", '<div style="display: none">{}</div>',
                        '<section aria-hidden="true">{}</section>', "<del>{}</del>"):
            fetch.return_value = page.replace(table, wrapper.format(table))
            assert cli.lookup([])["error"]["code"] == 6, wrapper
        for offset in ("+10:60", "+1100", "+11:00:00", "+11:60"):
            fetch.return_value = page.replace("+11:00", offset)
            assert cli.lookup([])["error"]["code"] == 6, offset
        fetch.return_value = page.replace(second, "").replace(first, "")
        assert cli.lookup([])["error"]["code"] == 6
        empty = sample["start"] + "".join(t["header"] + t["end"] for t in sample["tables"]) + sample["end"]
        for bad in ("", empty, empty.replace("</tbody>", "unavailable</tbody>"),
                    page.replace("<tr", "<other"), page[:-7], page + '<a rel="next">',
                    page.replace("Latest notices", "Older notices"), page.replace("Title", "Description"),
                    page.replace("T12:28", "T23:28").replace("+11:00", "+10:00"),
                    page.replace("2026-12-16", "2026-12-21"), page.replace("</tbody>", "")):
            fetch.return_value = bad
            assert cli.lookup([])["error"]["code"] == 6
        fetch.return_value = page
        clock.now.return_value = datetime.fromisoformat("2027-04-04T01:00:00+00:00")
        meta = cli.lookup([])["meta"]
        assert meta["partial"] and meta["page_over_90_days_old"]
        with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError()):
            assert cli.lookup([])["error"]["code"] == 3
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.lookup([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup([])["error"]["code"] == 5


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
