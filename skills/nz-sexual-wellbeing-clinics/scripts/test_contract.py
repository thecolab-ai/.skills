#!/usr/bin/env python3
"""Offline tests for directory completeness, alerts and independent hours rows."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch
import subprocess
import sys

import cli
from smoke_test import CLINIC, DIRECTORY, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    args = ["--clinic", "Tāone"]
    import re
    blank = re.sub("<a .*?</a>", "", DIRECTORY).replace("2 clinics", "0 clinics")
    empty = sample(index=blank)
    assert empty["results"] == [] and "No clinics listed" in empty["meta"]["notice"]
    assert sample(index=blank.replace("</html>", "List unavailable</html>"))["error"]["code"] == 6
    assert sample(index=DIRECTORY.replace("2 clinics", "0 clinics"))["error"]["code"] == 6
    item = r'<div class="o-clinic__appointment-times__item">.*?</div></div>'
    regular, holiday = CLINIC.split("Holiday hours")
    mixed = regular + "Holiday hours" + re.sub(item, "", holiday)
    data = sample(*args, page=mixed)
    assert [r["day"] for r in data["results"]] == ["Tuesday", "Third Friday of each month"]
    assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
    assert data["meta"]["total"] is None and data["meta"]["skipped"] == [cli.BLANK_HOLIDAY]
    assert "Holiday hours" in data["meta"]["notice"]
    assert data["meta"]["alerts"] and data["meta"]["holiday_section"]
    empty = sample(*args, page=re.sub(item, "", CLINIC))
    assert empty["error"]["code"] == 6 and not empty["results"]
    assert empty["meta"]["partial"] and empty["meta"]["skipped"] == [cli.BLANK_HOURS, cli.BLANK_HOLIDAY]
    no_regular = sample(*args, page=re.sub(item, "", regular) + "Holiday hours" + holiday)
    assert no_regular["results"] and {r["section"] for r in no_regular["results"]} == {"Holiday hours"}
    assert no_regular["meta"]["partial"] and no_regular["meta"]["skipped"] == [cli.BLANK_HOURS]
    assert no_regular["meta"]["total"] is None and not no_regular["meta"]["paging_complete"]
    assert sample(*args, page=re.sub(item, "Unable to load", CLINIC))["error"]["code"] == 6
    assert sample(*args, redirect=lambda url: url.rstrip("/"))["results"]
    assert sample(redirect=lambda url: cli.HOST)["error"]["code"] == 6
    assert sample(*args, redirect=lambda url: cli.INDEX)["error"]["code"] == 6
    named = DIRECTORY.replace("T&#x101;one", "Wellington Central").replace("/example/taone", "/wellington/wellington-central")
    title = CLINIC.replace("T&#x101;one Clinic", "Wellington Clinic").replace("/example/taone", "/wellington/wellington-central")
    assert sample("--clinic", "Wellington Clinic", index=named, page=title)["meta"]["clinic"] == "Wellington Central"
    assert sample("--clinic", "Wellington Clinic", index=named, page=CLINIC)["error"]["code"] == 6
    assert sample("--clinic", "“Taone”–Clinic")["results"]
    banner = CLINIC[CLINIC.index("<li "):CLINIC.index("</li>") + 5]
    assert sample(index=banner + DIRECTORY)["meta"]["alerts"][0]["summary"] == "Temporary closure at this site"
    site = banner.replace("#notice", "#holiday").replace("Temporary closure at this site", "Holiday changes")
    combined = sample(*args, index=site + banner + DIRECTORY)
    assert [a["summary"] for a in combined["meta"]["alerts"]] == ["Holiday changes", "Temporary closure at this site"]
    assert sample(*args, index=site.replace("message-summary", "description") + DIRECTORY)["error"]["code"] == 6
    panel = '<div class="o-clinic__accessibility-content  c-rich-text"><p>Lift &amp; ramp.</p><p>Level 1.</p></div>'
    marked = CLINIC.replace("</html>", panel + "</html>").replace("8:30am - 4:00pm", "8:30AM–4:00PM")
    accessible = sample(*args, page=marked)
    assert accessible["meta"]["accessibility"] == "Lift & ramp. Level 1."
    assert accessible["results"][0]["hours"] == "8:30AM–4:00PM"
    assert not accessible["meta"]["partial"]
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "lookup", return_value=accessible):
        assert cli.main(args) == 0
    assert out.getvalue().index("Temporary closure") < out.getvalue().index("Lift & ramp.") < out.getvalue().index("Tuesday")
    changed = sample(*args, page=marked.replace("<p>", "<section>"))
    assert changed["meta"]["accessibility"] is None and changed["meta"]["skipped"] == ["accessibility"]
    assert changed["meta"]["returned"] == changed["meta"]["total"] == 3
    for value in ("", " ", "not a clinic", "Tā", "../taone"):
        assert sample("--clinic", value)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", "denied", DIRECTORY.replace("2 clinics", "3 clinics"),
                DIRECTORY.replace("Island Clinics", "Island"), '<a rel="next">' + DIRECTORY):
        assert sample(index=bad)["error"]["code"] == 6
    wrong = CLINIC.replace("T&#x101;one Clinic", "Other Site Clinic")
    assert sample(*args, page=wrong).get("error", {}).get("code") == 6
    assert sample(*args, page=CLINIC.replace("T&#x101;one Clinic", "tAONE Clinic"))["results"]
    for index in (DIRECTORY.replace("/elsewhere/other-site", ""),
                  DIRECTORY.replace(' href="/elsewhere/other-site"', ""),
                  DIRECTORY.replace(" - Other Site", " - ")):
        data = sample(index=index)
        assert [r["clinic"] for r in data["results"]] == ["Tāone"]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"] == ["Directory row 2 (Other Site)"]
    bad_link = DIRECTORY.replace("/other-site", "/wrong-site")
    assert sample(index=bad_link)["meta"]["skipped_count"] == 1
    assert sample("--clinic", "Other Site", index=bad_link)["error"]["code"] == 6
    for bad in ("", CLINIC[:-9], CLINIC.replace("/taone", "/other"),
                CLINIC.replace("Holiday hours", "Events"), CLINIC.replace("Open hours", "Other"),
                CLINIC.replace("message-summary", "description"), CLINIC.replace("/alerts#", "/shop#")):
        assert sample(*args, page=bad)["error"]["code"] == 6
    for hours in ("", "3:30pm - 2:30pm", "8:75am - 3:00pm", "??"):
        data = sample(*args, page=CLINIC.replace("8:30am - 4:00pm", hours))
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Open hours row 1 (Tuesday)"]
        assert data["meta"]["returned"] == 2 and data["results"][-1]["hours"] == "Closed"
    no_specials = CLINIC.split("Holiday hours")[0] + "</div></html>"
    assert not sample(*args, page=no_specials)["meta"]["holiday_section"]
    stale = sample(*args, page=CLINIC.replace("Tuesday 1 January", "Tuesday 1 January 2019"))
    assert stale["meta"]["updated_date"] is None and "unknown" in stale["meta"]["notice"]
    assert stale["results"][-1]["day"].endswith("2019")
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        failure = sample(*args, page=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    tests()
    raise SystemExit(run_contract_test(ROOT))
