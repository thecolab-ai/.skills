#!/usr/bin/env python3
"""Check directory completeness, collisions and dated profile fields."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
INDEX = (FIX / "index.html").read_text(encoding="utf-8")
PROFILE = (FIX / "profile.html").read_text(encoding="utf-8")


def run(name="Canterbury", code=0, index=INDEX, profile=PROFILE, redirect=None):
    pages = iter([index, profile])

    def reply(url, **kwargs):
        page = next(pages)
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", redirect or url.removesuffix("/")

    out = io.StringIO()
    with patch.object(cli, "COUNT", 9), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch:
        assert cli.main(([name] if name is not None else []) + ["--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
        if code == 2:
            assert fetch.call_count <= 1
    else:
        assert data["meta"]["paging_complete"] and "unknown" in data["meta"]["warning"]
        assert fetch.call_count == (1 if name is None else 2)
    return data


def checks():
    run(code=6, index=INDEX + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>')
    run(code=0, index=INDEX + '<a data-rel="next" rel="next-week">Calendar</a>')
    run(code=6, redirect=cli.BASE)
    run(code=6, redirect=cli.DIRECTORY)
    index = run(None)
    assert len(index["results"]) == index["meta"]["indexed"] == 9
    data = run()
    assert data["meta"]["latest_data"] == "2019-11-05" and data["meta"]["directory_updated"] == "2023-11-24"
    row, = data["results"]
    assert row["freephone"] == "0800 324 636" and row["street_address"].startswith("200 Tuam")
    assert row["email"] == "ecinfo@ecan.govt.nz" and row["postal_address"].startswith("PO Box 345")
    links = INDEX.replace("</html>", """
        <li class=" ">ECAN &mdash; see <a href="/organisations/environment-canterbury/">Environment Canterbury</a></li>
        <li>Kaunihera ā-Rohe, Te — see <a href="/organisations/auckland-council/">Auckland Council</a></li>
        <li>HCC — see <a href="/organisations/hutt-city-council/">Hutt City Council</a></li>
        <li>HCC — see <a href="/organisations/upper-hutt-city-council/">Upper Hutt City Council</a></li>
        </html>""")
    assert run("ECan", index=links)["results"][0]["aliases"] == ["ECAN"]
    assert run(None, index=links)["results"][0]["aliases"] == ["Kaunihera ā-Rohe, Te"]
    auckland = PROFILE.replace("Environment Canterbury", "Auckland Council")
    for query in ("Te Kaunihera a–Rohe", "Kaunihera ā Rohe, Te"):
        assert run(query, index=links, profile=auckland)["results"][0]["council"] == "Auckland Council"
    # A second alias on a damaged link still rules out a unique match in either order.
    damaged = links.replace("</html>", '<li>Kaunihera ā-Rohe, Te — see '
                            '<a href="/organisations/hutt-city-council/">Unknown</a></li></html>')
    for query in ("Te Kaunihera a–Rohe", "Kaunihera ā Rohe, Te"):
        assert run(query, 6, index=damaged, profile=auckland)["meta"]["partial"]
    collision = run("HCC", 2, index=links)["error"]["message"]
    assert "Hutt City Council, Upper Hutt City Council" in collision
    broken = links.replace("Upper Hutt City Council", "Unknown")
    for query in ("Hutt", "HCC"):
        assert run(query, 6, index=broken)["meta"]["skipped_count"] == 1
    assert run("ECan", 6, index=links.replace("ECAN", "EC�N"))["meta"]["partial"]
    for new in ("Changed", "Taup�"):
        bad = INDEX.replace("Taupō", new)
        partial = run(None, index=bad)
        meta = partial["meta"]
        assert len(partial["results"]) == meta["indexed"] == 8 and meta["partial"]
        assert meta["skipped_count"] == 1 and "taupo-district-council" in meta["skipped"][0]
        assert run(index=bad)["results"][0]["phone"] == row["phone"]
        assert run("Taupo", 6, index=bad)["meta"]["skipped"] == meta["skipped"]
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "lookup", return_value=run(None, index=broken)), redirect_stdout(out), redirect_stderr(err):
        assert cli.main([]) == 0
    assert "partial index" in out.getvalue() and "ECAN" in out.getvalue()
    assert "Skipped 1 upper-hutt-city-council" in err.getvalue()
    taupo = PROFILE.replace("Environment Canterbury", "Taupo District Council")
    assert run("Taupō", profile=taupo)["results"][0]["council"] == "Taupō District Council"
    for term, label in (("Taupo", "Taupō District Council"), ("Hutt City Council", "Hutt City Council"),
                        ("Queenstown Lakes", "Queenstown-Lakes District Council")):
        assert run(term, profile=PROFILE.replace("Environment Canterbury", label))["results"][0]["council"] == label
    no_nz_addr = PROFILE.replace("New Zealand", "")
    assert run(profile=no_nz_addr)["results"][0]["street_address"].startswith("200 Tuam")
    padded_url = PROFILE.replace(f'href="{row["website"]}"', f'href="{row["website"].rstrip("/")} "')
    assert run(profile=padded_url)["results"][0]["website"] == row["website"].rstrip("/")
    abbrev_h1 = PROFILE.replace("<h1>Environment Canterbury</h1>", "<h1>Environment Canterbury (ECan)</h1>")
    assert run(profile=abbrev_h1)["results"][0]["council"] == "Environment Canterbury"
    for term in (" ", "!!!", "Unknown", "Hutt"):
        run(term, 2)
    for bad in ("", INDEX[:-12], INDEX.replace("auckland-council", "unknown"),
                INDEX + '<a rel="next">', INDEX.replace("2023-", "2099-")):
        run(code=6, index=bad)
    for bad in ("", PROFILE[:-12], PROFILE.replace("0800 324 636", "0800 111 111", 1),
                PROFILE.replace("Regional Council", "Department"), PROFILE.replace("Phone:", "Changed:"),
                PROFILE.replace("website", "unexpected"), PROFILE.replace("2019-11-05", "2019-02-31")):
        run(code=6, profile=bad)
    run(code=4, index=cli.nzfetch.Blocked("403"))
    run(code=5, profile=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(code=4, profile=limited)["error"]["retry_after"] == "20"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
