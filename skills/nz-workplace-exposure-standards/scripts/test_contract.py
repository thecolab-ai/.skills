#!/usr/bin/env python3
"""Exercise the exposure standard search and pages offline."""
import json
from pathlib import Path

import cli
from contract_test import audit_skill
from testkit import check_failures, fixture, run

LIVE = ["find", "67-64-1"]
VIEW = cli.ALL + "view/"


def check_fixtures() -> None:
    site = {cli.HOME: fixture("home.html"), "q=67-64-1&action_doSearch=Search": fixture("search-cas.html"),
            "q=silica&action_doSearch=Search": fixture("search-silica.html"), "q=zzzqqq&action_doSearch=Search": fixture("search-none.html"),
            VIEW + "acetone/": fixture("acetone.html"), VIEW + "silica-crystalline-all-forms/": fixture("silica.html"),
            cli.ALL + "browse/w/": fixture("letter-w.html")}
    # The fixture keeps the Show More button, so a second page follows. It holds no match, which ends the reading.
    site["q=67-64-1&action_doSearch=Search&start=20"] = site["q=67-64-1&action_doSearch=Search"].replace("67-64-1</div>", "1-11-1</div>")
    data = run(["find", "67-64-1"], site)
    assert data["results"] == [{
        "substance": "Acetone", "alternative_names": "2-propanone, dimethyl ketone", "cas_numbers": ["67-64-1"],
        "url": cli.ws.BASE + VIEW + "acetone/", "wes_twa": ["500 ppm", "1185 mg/m³"], "wes_stel": ["1000 ppm", "2375 mg/m³"],
        "wes_ceiling": [], "notations": ["bio: Exposure can also be estimated by biological monitoring."], "notes": None,
        "year_adopted": None, "next_review": None,
        "biological_exposure_indices": [{"determinant": "Acetone in urine", "sampling_time": "End of shift", "bei": "50mg/litre"}],
        "bei_notes": None, "bei_year_adopted": None}]
    meta = data["meta"]
    assert meta["latest_data"] == "2026-07" and meta["edition"] == 16 and "62251-" in meta["edition_pdf"]
    assert meta["matched"] == 1 and "not prescribed" in meta["note"] and not meta["partial"]

    assert "more pages" in meta["search_note"]
    run(["find", "67-64-1"], {**site, VIEW + "acetone/": fixture("silica.html")}, 6)
    run(["find", "67-64-1"], {**site, VIEW + "acetone/": fixture("acetone.html").replace("67-64-1", "67-64-2")}, 6)
    bad_letter = fixture("letter-w.html").replace("CAS numbers:", "Number:", 1)
    partial = run(["names", "w"], {**site, cli.ALL + "browse/w/": bad_letter})
    assert partial["meta"]["partial"] and partial["meta"]["matched"] == 4 and "Warfarin" in partial["meta"]["skipped"][0]
    first = run(["find", "silica", "--limit", "1"], site)
    assert first["results"][0]["wes_twa"] == ["0.025(r) mg/m³"] and first["results"][0]["cas_numbers"] == []
    assert first["meta"]["matched"] == 4 and first["meta"]["truncated"] and first["meta"]["other_matches"] == ["Silica-Amorphous", "Silica fused", "Methyl silicate"]

    none = run(["find", "zzzqqq"], site)
    assert none["results"] == [] and "does not mean" in none["meta"]["no_match_note"]
    # The site's search is fuzzy. A near name is offered, and never given as the answer.
    fuzzy = {**site, "q=silicon&action_doSearch=Search": site["q=silica&action_doSearch=Search"].replace('value="silica"', 'value="silicon"')}
    near = run(["find", "silicon"], fuzzy)
    assert near["results"] == [] and near["meta"]["nearest_names"][0].startswith("Silica")

    # Two indices, a value without a unit, and a standard that was removed.
    fluoride = cli.substance(fixture("fluorides.html"))
    assert [(b["sampling_time"], b["bei"]) for b in fluoride["biological_exposure_indices"]] == [("Prior to shift", "2mg/litre"), ("End of shift", "3mg/litre")]
    assert fluoride["notations"] == ["bio: Exposure can also be estimated by biological monitoring."] and fluoride["bei_year_adopted"] == "2018"
    cadmium = cli.substance(fixture("cadmium.html"))
    assert cadmium["wes_twa"] == ["0.004(r)"] and "no unit" in cadmium["remarks"][0] and len(cadmium["notations"]) == 2
    removed = cli.substance(fixture("aluminium-alkyls.html"))
    assert removed["wes_twa"] == [] and "harmless" in removed["remarks"][0] and "removed" in removed["notes"]

    letter = run(["names", "W"], site)
    assert letter["meta"]["matched"] == 5 and letter["results"][0]["substance"] == "Warfarin" and letter["results"][1]["cas_numbers"] == []
    run(["names", "x"], {**site, cli.ALL + "browse/x/": fixture("letter-w.html")}, 6)  # the page for another letter
    for bad in (["find"], ["find", "-"], ["find", "67641"], ["names", "wood"], ["names"], ["find", "lead", "--limit", "x"]):
        run(bad, site, 2)

    broken = {**site, VIEW + "silica-amorphous/": "<html><body><h1>Sorry</h1></body></html>"}
    part = run(["find", "silica", "--limit", "2"], broken)
    assert part["meta"]["partial"] and part["meta"]["skipped_count"] == 1 and len(part["results"]) == 1
    run(["find", "67-64-1"], {**site, VIEW + "acetone/": site[VIEW + "acetone/"].replace("<dt>STEL</dt>", "<dt>Short term</dt>")}, 6)
    run(["find", "67-64-1"], {**site, VIEW + "acetone/": cli.ws.nzfetch.Blocked("challenge")}, 4)
    run(["find", "67-64-1"], {**site, cli.HOME: site[cli.HOME].replace("16th edition of the book", "book")}, 6)
    run(["find", "silica"], {**site, "q=silica&action_doSearch=Search": site["q=zzzqqq&action_doSearch=Search"]}, 6)  # another search's page
    check_failures(["find", "acetone"])


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    report["checks"].append("source_fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
