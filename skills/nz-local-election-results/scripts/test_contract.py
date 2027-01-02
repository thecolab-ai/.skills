#!/usr/bin/env python3
"""Offline tests over the layout of the real result papers, with made-up people and votes."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
import pdf_text
import results
from common import SourceChanged, nzfetch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
from contract_test import run_contract_test  # noqa: E402

DATA = json.loads((SKILL / "tests/fixtures/papers.json").read_text(encoding="utf-8"))


def run(*argv, swap=None):
    """Serve each address from the fixtures. PDFs are stood in for by their rows of text."""
    swap = swap or {}

    def reply(url, **_):
        name = next((n for n in {**DATA["pages"], **DATA["papers"]} if url.endswith(n)), None)
        body = swap.get(name, {**DATA["pages"], **DATA["papers"]}.get(name))
        assert body is not None, url
        if isinstance(body, Exception):
            raise body
        return (body if isinstance(body, str) else json.dumps(body)).encode(), "x", url

    def read(blob):
        if not blob.startswith(b"["):
            raise pdf_text.PdfError("not a PDF")
        return [{"page": 1, "unreadable": None, "rows": [{"text": r, "hidden": None} for r in json.loads(blob)]}]

    with patch.object(nzfetch, "fetch_bytes", side_effect=reply), patch.object(pdf_text, "read_pdf", side_effect=read):
        return cli.run([*argv, "--json"])


GW25, GW22, PN25, MAYOR, WARD, MAORI = (next(n for n in DATA["papers"] if part in n) for part in
                                        ("2025-Local", "2022-Triennial", "lge2025", "mayor", "hirawanui", "puao"))


def edited(name, old, new):
    assert any(old in row for row in DATA["papers"][name]), old
    return {name: [row.replace(old, new) for row in DATA["papers"][name]]}


def regional():
    data = run("results", "--election", "gw-2025")
    north, south, alone, poll = data["results"]
    assert (north["vacancies"], north["quota_first_count"], north["quota_last_count"], north["informal_votes"], north["blank_votes"]) == (2, 200, 190.5, 10, 1020)
    first, second, third = north["candidates"]
    assert (first["first_count_votes"], first["decided_at_count"], first["votes_when_decided"]) == (250, 1, 250)
    assert second["affiliation"] is None and (second["first_count_votes"], second["votes_when_decided"]) == (150, 191.25)
    assert third["status"] == "excluded" and third["affiliation"] == "Example Party"
    assert south["quota_first_count"] == 100 and south["contest"] == "Kāpiti South Regional Constituency"
    assert alone["unopposed"] and alone["candidates"][0]["name"] == "Alex EXAMPLE" and alone["quota_last_count"] is None
    assert poll["options"][0] == {"option": "KEEP THE EXAMPLE", "votes": 1300} and poll["blank_votes"] == 55
    assert data["meta"]["latest_data"] == "2025-10-18" and data["meta"]["complete"] and "do not rank" in data["meta"]["how_to_read"]
    old = run("results", "--election", "gw-2022")
    assert [c["contest"] for c in old["results"]][-1] == "Wairarapa Constituency" and old["results"][-1]["unopposed"]
    one = run("results", "--election", "gw-2026-wairarapa")
    assert [p["status"] for p in one["results"][0]["candidates"]] == ["elected", "excluded"]
    assert one["results"][0]["candidates"][0]["first_count_votes"] is None and "no vote counts" in one["meta"]["note"]


def city():
    data = run("results", "--election", "pncc-2025")
    mayor, ward, maori, poll = data["results"]
    assert mayor["voting_documents"] == 330 and [p["first_count_votes"] for p in mayor["candidates"]] == [200, 100]
    assert ward["candidates"][1] == {"name": "SAMPLE, Kim", "affiliation": None, "status": "elected", "first_count_votes": 80,
                                     "decided_at_count": 2, "votes_when_decided": 95.5}
    assert poll["options"][0]["votes"] == 170 and poll["informal_votes"] == 3
    # The 2022 file puts the quota after the status, so the votes sit in another column.
    old = run("results", "--election", "pncc-2022")
    assert old["results"][0]["candidates"][0]["votes_when_decided"] == 200 and old["results"][0]["candidates"][0]["first_count_votes"] is None
    ward = run("results", "--election", "pncc-2022", "--contest", "Te Puao", "--candidate", "Pat")
    assert "error" not in ward and ward["meta"]["complete"] and len(ward["meta"]["source_files"]) == 3
    result, = ward["results"]
    assert result["unopposed"] and result["vacancies"] == result["candidates_in_contest"] == 2
    assert [p["name"] for p in result["candidates"]] == ["Pat Example"]
    bad = {"Previous-election-results": "Local government elections 2022"}
    assert run("results", "--election", "pncc-2022", "--candidate", "Pat", swap=bad)["error"]["code"] == 6
    # Losing one count report keeps the result and says what is missing.
    part = run("results", "--election", "pncc-2025", swap={WARD: nzfetch.FetchError("timeout")})
    assert part["results"][1]["candidates"][0]["first_count_votes"] is None and part["results"][0]["candidates"][0]["first_count_votes"] == 200
    assert not part["meta"]["complete"] and "could not be read" in part["meta"]["note"]


def finding():
    data = run("results", "--election", "gw-2025", "--contest", "kapiti")
    assert len(data["results"]) == 1 and data["meta"]["contests_in_election"] == 4
    data = run("results", "--election", "pncc-2025", "--candidate", "kim sample")
    assert [c["contest"] for c in data["results"]] == ["Te Hirawanui General Ward"]
    assert len(data["results"][0]["candidates"]) == 1 and data["results"][0]["candidates_in_contest"] == 3
    none = run("results", "--election", "gw-2025", "--candidate", "nobody")
    assert "error" not in none and none["results"] == [] and "Nobody of that name" in none["meta"]["note"]
    wrong = run("results", "--election", "gw-2025", "--contest", "Atlantis")
    assert wrong["error"]["code"] == 2 and "Kāpiti South" in wrong["error"]["message"]


def filings():
    data = run("returns", "--election", "gw-2025")
    assert len(data["results"]) == 2 and data["meta"]["latest_data"] == "2025-12-12"
    data = run("returns", "--election", "pncc-2025")
    assert [(r["title"], r["group"]) for r in data["results"]] == [("Kim Sample", "Mayoral"), ("Kim Sample", "Example ward"), ("Lee Specimen - withdrew", "Example ward")]
    old = run("returns", "--election", "pncc-2019")
    assert len(old["results"]) == 1 and len(old["results"][0]["more_files"]) == 1
    none = run("returns", "--election", "gw-2025", "--candidate", "nobody")
    assert "error" not in none and none["results"] == [] and "does not show that none was filed" in none["meta"]["note"]
    assert not run("returns", "--election", "pncc-2025", "--limit", "1")["meta"]["complete"]
    page = "2025-election-results-and-returns/"
    odd = run("returns", "--election", "gw-2025", swap={page: DATA["pages"][page].replace("12 Dec 2025", "soon")})
    assert len(odd["results"]) == 1 and odd["meta"]["skipped_count"] == 1 and not odd["meta"]["complete"]
    listed = run("elections")
    assert len(listed["results"]) == 6 and listed["meta"]["complete"]
    newer = run("elections", swap={"/your-council/elections/": DATA["pages"]["/your-council/elections/"].replace("2025-election", "2028-election")})
    assert not newer["meta"]["complete"] and "2028-election" in newer["meta"]["note"]


def failures():
    for name, old, new in ((GW25, "(2 vacancies)", "(3 vacancies)"), (GW25, "first iteration: 200.", "first iteration: 100."),
                           (GW25, "The final result for", "The progress result for"), (GW25, "18 October 2025", "soon"),
                           (GW25, "Kapiti South Constituency", "Elsewhere Constituency"), (PN25, "Result Type: | Final", "Result Type: | Preliminary"),
                           (PN25, "| Affiliation | Iteration |", "| Iteration | Affiliation |"),
                           (MAYOR, "| 200 |", "| 201 |")):
        election = "gw-2025" if name == GW25 else "pncc-2025"
        assert run("results", "--election", election, swap=edited(name, old, new))["error"]["code"] == 6, (old, new)
    assert run("results", "--election", "gw-2025", swap={GW25: "<html>"})["error"]["code"] == 6
    page = "2026-wairarapa-by-election-results-and-returns/"
    for old, new in (("Excluded", "Pending"), (">final<", ">provisional<"), ("Affiliation", "Party")):
        assert run("results", "--election", "gw-2026-wairarapa", swap={page: DATA["pages"][page].replace(old, new)})["error"]["code"] == 6
    try:
        results.first_counts(["Number: | 2", "101 | A | 5 | 0 | 0 | 1 | x"])
        raise AssertionError("a report without count 1 was accepted")
    except SourceChanged:
        pass
    for argv in (("results",), ("results", "--election", "akl-2025"), ("results", "--election", "gw-2025", "--candidate", " "),
                 ("returns", "--election", "gw-2025", "--limit", "0"), ()):
        assert run(*argv)["error"]["code"] == 2, argv
    for exc, code in ((nzfetch.Blocked("block"), 4), (nzfetch.FetchError("timeout"), 5)):
        assert run("results", "--election", "gw-2025", swap={GW25: exc})["error"]["code"] == code


def regression():
    index = "/your-council/elections/"
    for body in ("<html>Maintenance</html>", nzfetch.WrongPage("HTTP 206"), nzfetch.UnexpectedReply("HTTP 400")):
        assert run("elections", swap={index: body})["error"]["code"] == 6
    for name, old, new in ((GW25, "18 October 2025", "39 October 2025"), (GW25, "Result type: Final", "Result type: Progress"),
                           (GW25, "1 | SAMPLE Pat |", "1 | UNKNOWN |"), (GW25, "REMOVE THE EXAMPLE | 900", ""),
                           (PN25, "Generated on:", "Unknown:"), (PN25, "Blanks: | 20", "Blanks: | unknown"),
                           (PN25, "Blanks: | 20", ""), (PN25, "994 | Blank", "Blank")):
        election = "gw-2025" if name == GW25 else "pncc-2025"
        assert run("results", "--election", election, swap=edited(name, old, new))["error"]["code"] == 6, old
    for old, new in (("Result Type: | Final", "Result Type: | Progress"), ("104 | SAMPLE", "115 | SAMPLE"),
                     ("| 200 |", "| missing |")):
        part = run("results", "--election", "pncc-2025", "--contest", "Mayor", swap=edited(MAYOR, old, new))
        assert not part["meta"]["complete"] and "could not be read" in part["meta"]["note"]
        assert part["results"][0]["candidates"][0]["first_count_votes"] is None
    page = "2025-election-results-and-returns/"
    bad = DATA["pages"][page].replace("12 Dec 2025", "42 Dec 2025")
    part = run("returns", "--election", "gw-2025", swap={page: bad})
    assert len(part["results"]) == 1 and not part["meta"]["complete"] and "unreadable" in part["meta"]["note"]
    page = "2026-wairarapa-by-election-results-and-returns/"
    body = DATA["pages"][page]
    date = body.split('text-uppercase">')[1].split("<")[0]
    part = run("results", "--election", "gw-2026-wairarapa", swap={page: body.replace(date, "45 Feb 2026")})
    assert part["meta"].get("latest_data") is None and not part["meta"]["complete"]
    page = "Election-donations-and-expenses"
    body = DATA["pages"][page]
    assert run("returns", "--election", "pncc-2019", swap={page: body.replace("/files/assets/o2", "https://example.org/files/assets/o2")})["error"]["code"] == 6
    split = body.replace('<a href="/files/assets/o2.jpg">', '</li><li><a href="/files/assets/o2.jpg">').replace(
        "<h2>Site Footer", '<a href="/files/assets/o2.jpg">Kim Sample</a></li><h2>Site Footer')
    old = run("returns", "--election", "pncc-2019", swap={page: split})
    assert len(old["results"]) == 2 and "more_files" not in old["results"][0] and old["meta"]["complete"]
    empty = "<h2>Election donations and expenses 2025</h2><p>No returns have been received.</p>"
    assert run("returns", "--election", "pncc-2025", swap={page: empty})["results"] == []


if __name__ == "__main__":
    regression()
    regional()
    city()
    finding()
    filings()
    failures()
    raise SystemExit(run_contract_test(SKILL))
