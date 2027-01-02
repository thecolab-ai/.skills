#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real page and files."""
import gzip
from datetime import date
from unittest import mock

import cli
import support
from harness import FIXTURES, check, offline, text, zipped

LIVE_PROBES = (
    (("downtime", "--area", "Whangarei", "--layer", "1"), 24),
    (("faults", "--area", "Dunedin", "--months", "3"), 9),
    (("premises", "--provider", "Enable"), 2),
)
PAGES = {
    "/information-disclosed-by-fibre-providers/": (FIXTURES / "index.html").read_bytes(),
    "Fibre_ID_Quality_2026.07.1.csv.gz": zipped("quality.csv"),
    "Fibre_ID_Finance_AM_2026.07.1-csv.gz": zipped("finance.csv"),
}


def quality(*changes: tuple[str, str]) -> dict:
    return {**PAGES, "Fibre_ID_Quality_2026.07.1.csv.gz": zipped("quality.csv", *changes)}


def run() -> None:
    code, data = offline(PAGES, "downtime", "--area", "Whangarei", "--provider", "Chorus", "--months", "12")
    check("too few months are incomplete", code == 0 and not data["meta"]["complete"])
    code, data = offline(quality(("2025-11-30", "2025-10-31")), "downtime", "--area", "Whangarei", "--provider", "Chorus", "--from", "2025-10", "--to", "2025-12")
    check("missing months are flagged", code == 0 and not data["meta"]["complete"])
    code, data = offline(quality(("4.51,minutes", "4.51,hours")), "downtime", "--area", "Whangarei", "--provider", "Chorus", "--months", "1", "--layer", "1")
    check("hours cannot be labelled minutes", code == 0 and data["results"][0]["average_unplanned_minutes_per_connection"] is None and not data["meta"]["complete"])
    check("invalid typed percentage", cli.figure({"VALUE": "", "TEXT_INPUT": "120%"}, cli.PERCENT) == (None, False))
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "downtime", "--area", "Whangārei", "--layer", "1", "--months", "1")
    found = {r["provider"]: r for r in data["results"]}
    check("both networks in one town, each at its own newest month", code == 0 and set(found) == {"Chorus", "Northpower Fibre"} and
          found["Chorus"]["month"] == "2025-12" and found["Northpower Fibre"]["month"] == "2025-03", data)
    check("published averages", found["Chorus"]["average_unplanned_minutes_per_connection"] == 4.51 and
          found["Northpower Fibre"]["average_unplanned_minutes_per_connection"] == 0.31, found)
    check("totals are kept apart from averages", found["Chorus"]["unplanned_minutes_all_connections"] == 64660.67, found)
    check("provenance", data["meta"]["file_release"] == "2026.07.1" and data["meta"]["complete"] and data["meta"]["newest_month_by_provider"]["Chorus"] == "2025-12", data["meta"])

    code, data = offline(PAGES, "downtime", "--area", "Auckland", "--layer", "1", "--months", "1")
    check("an exact name does not hide a longer one", {r["provider"] for r in data["results"]} == {"Chorus", "Tuatahi First Fibre"}, data)
    code, data = offline(PAGES, "faults", "--area", "Whangarei", "--provider", "chorus", "--months", "1")
    layer = next(r for r in data["results"] if r["fault_location"] == "Layer 1")
    check("proportions become percentages", layer["restored_within_expected_time_percent"] == 65.38 and layer["faults_per_100_connections"] == 0.36, layer)
    code, data = offline(PAGES, "faults", "--provider", "Enable", "--from", "2022-01", "--limit", "500")
    typed = [r for r in data["results"] if r["month"] != "2025-06"]
    check("percentages typed as text are read", code == 0 and typed and typed[0]["restored_within_expected_time_percent"] == 100, typed)
    check("months before the series are flagged", not data["meta"]["complete"] and "INCOMPLETE" in str(data["meta"]["warnings"]), data["meta"])
    code, data = offline(PAGES, "connections", "--area", "Whangarei", "--provider", "Chorus", "--months", "1")
    none = [r for r in data["results"] if r["connections_provisioned"] == 0]
    check("no connections means no median, not zero days", code == 0 and none and all(r["median_days"] is None for r in none), data)
    check("order types with nothing are counted", data["meta"]["records_with_no_figures"] >= 1, data["meta"])

    code, data = offline(PAGES, "premises", "--provider", "Enable")
    check("premises passed", code == 0 and {(r["area"], r["premises_passed"]) for r in data["results"]} == {("Christchurch", 222670), ("All areas", 222670)}, data)
    code, data = offline(PAGES, "premises", "--provider", "Enable", "--forecast")
    check("forecasts only when asked, and labelled", {r["kind"] for r in data["results"]} == {"actual", "forecast for 5 years later"}, data)
    code, data = offline(PAGES, "premises", "--area", "Napier and Hastings", "--all-years")
    check("ampersands match and years are listed", code == 0 and len(data["results"]) == 4, data)
    code, data = offline(PAGES, "premises", "--area", "total")
    check("totals can be asked for", code == 0 and {r["area"] for r in data["results"]} == {"All areas"} and len(data["results"]) == 4, data)
    code, data = offline(PAGES, "areas")
    check("areas are listed", code == 0 and len(data["results"]) >= 4, data)

    for bad, words in ((("downtime", "--area", "Raglan"), "Choose from"), (("faults", "--provider", "Spark"), "Enable"), (("downtime", "--from", "2025-13"), "YYYY-MM"),
                       (("downtime", "--from", "2027-01"), "run from"), (("downtime", "--from", "2025-12", "--to", "2025-11"), "after"),
                       (("downtime", "--layer", "3"), "invalid choice"), (("downtime", "--area", ""), "empty"), (("downtime", "--months", "0"), "above 0")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)
    code, data = offline(PAGES, "downtime", "--area", "Whangarei", "--from", "2025-06", "--to", "2025-08")
    check("a period with no months in it is a true empty answer", code == 0 and data["results"] == [] and "Northpower Fibre figures end in 2025-03" in str(data["meta"]["warnings"]), data)

    code, data = offline(quality(("4.51,minutes", "soon,minutes")), "downtime", "--area", "Whangarei", "--provider", "Chorus", "--months", "1", "--layer", "1")
    check("one unreadable figure is named and the rest returned", code == 0 and data["results"][0]["average_unplanned_minutes_per_connection"] is None and
          data["results"][0]["average_connections"] and data["meta"]["skipped_records"] == 1 and not data["meta"]["complete"], data)
    code, data = offline(quality(("OBS_MONTH", "MONTH")), "downtime")
    check("a renamed column is an error", code == 6 and "OBS_MONTH" in data["error"]["message"], data)
    code, data = offline(quality(("Average downtime|", "Mean downtime|"), ("Notification of outages", "Notice of outages"), ("Average number of connections", "Mean connections")), "downtime")
    check("renamed measures are an error, not an empty answer", code == 6, data)
    code, data = offline({**PAGES, "Fibre_ID_Quality_2026.07.1.csv.gz": PAGES["Fibre_ID_Quality_2026.07.1.csv.gz"][:2000]}, "downtime")
    check("a cut-off file is an error", code == 6 and "gzipped" in data["error"]["message"], data)
    code, data = offline({**PAGES, "Fibre_ID_Quality_2026.07.1.csv.gz": gzip.compress(b"")}, "downtime")
    check("an empty file is an error", code == 6, data)
    code, data = offline({**PAGES, "Fibre_ID_Quality_2026.07.1.csv.gz": support.SkillError(4, "network error: blocked")}, "downtime")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    with mock.patch.object(support, "today", lambda: date(2028, 12, 1)):
        code, data = offline(PAGES, "downtime")
    check("old figures are flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Whangarei" in text(PAGES, "downtime", "--area", "Whangarei"))


if __name__ == "__main__":
    run()
