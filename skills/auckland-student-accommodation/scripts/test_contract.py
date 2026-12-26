#!/usr/bin/env python3
"""Offline checks for residence table variants and incomplete rates."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
STUDIO = "55-symonds"


def check(slug=STUDIO, code=0, year=2027, source=None, *, human=False):
    if source is None:
        source = [PAGES["index"], PAGES.get(slug)]
    out = io.StringIO()
    replies = iter(source)

    def reply(url, **kwargs):
        value = next(replies)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, tuple):
            return value
        return value.encode(), "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(year, 1, 1, tzinfo=cli.nztime.NZ)):
        actual = cli.main([slug] if human else [slug, "--json"])
    if human:
        assert actual == code
        return out.getvalue()
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith("https://www.auckland.ac.nz/")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] <= meta["total"]
    assert meta["latest_data"] == "2027" and meta["paging_complete"]
    return data


def check_fixtures():
    data = check()
    assert data["meta"]["library_walk"] == "8 minutes"
    assert "conflicted" in data["meta"]["note"] and "couples only" in data["meta"]["room_notes"][0]
    assert data["results"][1]["weekly_rates_nzd"] == [520, 570]
    assert data["results"][0]["residential_periods"] == ["52 weeks", "42 weeks"]
    assert "21 weeks" in data["meta"]["agreement_periods"][0]
    assert len(data["meta"]["agreement_notes"]) == 2
    assert check("waiparuru-hall")["meta"]["agreement_periods"] == ["Full academic year: 39 weeks"]
    apt = check("university-hall-apartments")
    assert "5-minute" in apt["meta"]["profile_library_distance"] and apt["meta"]["library_walk"] == "10 minutes"
    assert len(apt["results"][0]["residential_periods"]) == 2 and "allocation unknown" in apt["meta"]["note"]
    assert check("waiparuru-hall")["results"][1]["weekly_rates_nzd"] == [610]
    assert "medical needs" in check("stuart-mccutcheon-house")["meta"]["room_notes"][0]
    index, studio = PAGES["index"], PAGES[STUDIO]
    check("“Waipārūrū—Hall”", source=[index, PAGES["waiparuru-hall"]])
    ororke = PAGES["waiparuru-hall"].replace("Waipārūrū Hall", "O’Rorke Hall")
    assert check("O’Rorke Hall", source=[index, ororke])["meta"]["residence"] == "O'Rorke Hall"
    fields = ("<tr><td>Location</td><td>Example street</td></tr>"
              "<tr><td>Catering</td><td>Self-catered</td></tr>"
              "<tr><td>Student type</td><td>Postgraduate</td></tr>")
    rich = check(source=[index, studio.replace("<tbody>", "<tbody>" + fields, 1)])
    assert rich["meta"]["catering"] == "Self-catered" and rich["meta"]["location"] == "Example street"
    assert rich["meta"]["student_type"] == "Postgraduate" and rich["results"][0]["features"] == "Example"
    styled = fields.replace("<tr>", '<tr class="profile">')
    assert check(source=[index, studio.replace("<tbody>", "<tbody>" + styled, 1)])["meta"]["location"] == "Example street"
    for link in ('<link rel = "alternate next" href="/2">', '<a rel=next href="/2">Next</a>',
                 '<a href="?page=2">Next</a>'):
        check(code=6, source=[index.replace("</html>", link + "</html>"), studio])
        check(code=6, source=[index, studio.replace("</html>", link + "</html>")])
    output = check(source=[index, studio.replace("<tbody>", "<tbody>" + fields, 1).replace("$515.00", "")],
                   human=True)
    assert "1 of 2 room types" in output and "Studio Deluxe)" in output and "Self-catered" in output
    cents = check(source=[index, studio.replace("$465.00", "$465.50")])
    assert cents["results"][0]["weekly_rates_nzd"] == [465.50, 515]
    for old, new in (("$515.00", ""), (">52 weeks<", ">42 weeks<"), ("$465.00", "$x"),
                     (">52 weeks<", ">-52 weeks<"), (">52 weeks<", ">0 weeks<"),
                     (">52 weeks<", ">42 weeks*<")):
        partial = check(source=[index, studio.replace(old, new, 1)])
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["complete"]
        assert "Studio Deluxe" in partial["meta"]["skipped"][0] and partial["meta"]["total"] == 2
        assert partial["results"][0]["weekly_rates_nzd"] == [520, 570] and partial["meta"]["returned"] == 1
    for old in ("10-15 minutes", "grafton-hall"):
        meta = check(source=[index.replace(old, "-", 1), studio])["meta"]
        assert meta["skipped_count"] == 1 and "Grafton Hall" in meta["skipped"][0]
    check(code=6, source=[index, studio.replace(".00", "")])
    check(code=6, source=[(index.encode(), "text/html", cli.BASE + "?next")])
    check(code=6, source=[index, (studio.encode(), "text/html", cli.BASE)])
    check(code=6, source=[(index.encode(), "text/plain", cli.BASE)])
    for key, old, new in (("index", "8 minutes", "-"), (STUDIO, "21 weeks", ""), (STUDIO, "52 weeks", "42 weeks"),
                          (STUDIO, "<p>**Preference test</p>", ""),
                          (STUDIO, "Residential agreement period", "unknown"), ("index", "(2027)", "(2025)"),
                          ("index", "55-symonds", "unknown"), (STUDIO, "couples only", "other"),
                          (STUDIO, "weekly rate", "monthly rate"),
                          (STUDIO, "</html>", ""), (STUDIO, "</html>", '<a rel="next"></a></html>')):
        assert old in PAGES[key]
        check(code=6, source=[PAGES[k].replace(old, new, 1) if k == key else PAGES[k] for k in ("index", STUDIO)])
    check(code=6, year=2028)
    check(code=6, source=[""])
    check("unknown", 2, source=[])
    check(code=4, source=[cli.nzfetch.Blocked("blocked")])
    check(code=5, source=[PAGES["index"], cli.nzfetch.FetchError("unavailable")])
    assert check(code=4, source=[cli.nzfetch.RateLimited("429", retry_after="45")])["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("room types, rates, periods, notes, errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
