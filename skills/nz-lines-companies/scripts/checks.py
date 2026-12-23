#!/usr/bin/env python3
"""Offline checks: the real CLI run against small trimmed source files."""
from __future__ import annotations

import gzip
import io
import json
import pathlib
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import cli
import support

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def call(route, *argv: str) -> tuple[int, dict]:
    """Run a command with route(url) -> bytes in place of the network."""
    out = io.StringIO()
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert (code == 0) == ("error" not in data) and (code == 0 or data["results"] == []), data
    # The plain-text form must work, or fail, the same way.
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (route(url), "", url)), \
            redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        assert cli.main(list(argv)) == code
    return code, data


def raises(error):
    def route(_url):
        raise error
    return route


def check_source_failures(*argv: str) -> None:
    """Blocked, missing, timed-out and web-page answers are errors, never an empty result."""
    fetch = support.nzfetch
    assert call(raises(fetch.Blocked("HTTP 403")), *argv)[0] == 4
    code, data = call(raises(fetch.RateLimited("HTTP 429", retry_after="60")), *argv)
    assert code == 4 and data["error"]["retry_after"] == "60"
    assert call(raises(fetch.FetchError("HTTP 404 from x")), *argv)[0] == 5
    assert call(raises(fetch.FetchError("network error: timed out")), *argv)[0] == 5
    assert call(lambda _: b"<html>maintenance</html>", *argv)[0] == 6
    assert call(lambda _: b"", *argv)[0] == 6


LIVE_PROBES = [(["compare", "Top Energy", "Northpower"], 2), (["interruptions", "--company", "Aurora"], 25), (["worst-feeders", "--company", "Northpower"], 1)]
NAMES = {"EDB_PAT": "performance.csv", "10a_interruptions": "interruptions.csv", "10vi_worst": "feeders.csv"}


def source(edit=None, page=None, squash=True):

    links = "".join(f'<a href="/assets/{name}">x</a>' for name in (
        "EDB_PAT_amp_2026-12-1-csv.gz", "EDB_PAT_2026.12.1.xlsx", "Uploads/EDB_ID_10a_interruptions_2026.09.1.csv.gz",
        "Uploads/EDB_ID_10vi_worst_feeders_2026.09.1.csv.gz"))

    def route(url: str) -> bytes:
        if not url.endswith(".gz"):
            return (links if page is None else page).encode()
        text = (FIXTURES / next(file for part, file in NAMES.items() if part in url)).read_text(encoding="utf-8")
        body = (edit(text) if edit else text).encode()
        return gzip.compress(body) if squash else gzip.compress(body)[:-200]
    return route


def run() -> None:
    live = source()
    code, data = call(live, "compare", "top energy", "NORTHPOWER")
    top, north = data["results"]
    assert code == 0 and (top["unplanned_minutes"], top["planned_minutes"], top["minutes_without_power"]) == (1308.1, 202.5, 1510.8), top
    assert north["customers"] == 65166 and data["meta"]["latest_data"] == "2026-03-31" and data["meta"]["file_release"] == "2026-12"
    assert top["return_on_investment_percent"] == 3.17 and top["line_charge_revenue_per_customer_nzd"] == 1576, top
    assert call(live, "compare", "Top Energy", "top energy")[0] == 2 and call(live, "compare", "Top Energy", "Gotham Power")[0] == 2
    code, data = call(live, "reliability", "--company", "Nelson", "--from", "2025")
    assert [r["year"] for r in data["results"]] == [2025, 2026] and "acquired" in data["meta"]["note"] and data["meta"]["complete"] is True, data
    # Regression: years before the first disclosure were left out without a word.
    for argv in (("reliability", "--company", "Nelson"), ("reliability", "--company", "Nelson", "--by-cause"), ("finances", "--company", "Nelson"),
                 ("compare", "Nelson", "Northpower")):
        meta = call(live, *argv, "--from", "2010")[1]["meta"]
        assert meta["complete"] is False and "2010 to " in meta["warnings"][0], (argv, meta)
    code, data = call(live, "reliability")
    assert [r["company"] for r in data["results"]] == ["Top Energy", "Northpower", "Nelson Electricity"], "forecast years are not results"
    code, data = call(live, "reliability", "--company", "Northpower", "--by-cause")
    assert abs(sum(r["minutes"] for r in data["results"]) - 581.1) < 0.5, "causes add up to the published total"
    assert call(live, "reliability", "--by-cause")[0] == 2 and call(live, "reliability", "--year", "1999")[0] == 2
    print("[PASS] reliability and finance figures match the disclosed totals, results only")

    def recast(company: str, measure: str, cause: str, amount: str, year: str = "2026"):
        """Replace one published cause figure."""
        def edit(text: str) -> str:
            lines = text.split("\n")
            at = [i for i, line in enumerate(lines) if f",Reliability by cause,{company},{year},ID,10(ii),{measure},{cause}," in line]
            assert len(at) == 1, (company, measure, cause, at)
            cells = lines[at[0]].split(",")
            cells[12 if cells[12].replace(".", "").isdigit() else 11] = amount
            lines[at[0]] = ",".join(cells)
            return "\n".join(lines)
        return source(edit)

    # Regression: the list by cause showed a blank as a null in an answer marked complete, and dropped a cause named only under power cuts.
    _, data = call(recast("Northpower", "SAIDI", "Adverse weather", "NA"), "reliability", "--company", "Northpower", "--by-cause")
    assert data["meta"]["complete"] is False and "no minutes for Adverse weather; the minutes by cause do not add up" in data["meta"]["warnings"][0], data["meta"]
    _, data = call(recast("Nelson Electricity", "SAIDI", "Lightning", "NA", "2025"), "reliability", "--company", "Nelson", "--year", "2025", "--by-cause")
    assert data["meta"]["complete"] is True and "no minutes for Lightning. The other causes add up" in data["meta"]["warnings"][0], data["meta"]
    drop = source(lambda text: "".join(line for line in text.splitlines(True) if ",Reliability by cause,Northpower,2026,ID,10(ii),SAIDI,Adverse weather," not in line))
    _, data = call(drop, "reliability", "--company", "Northpower", "--by-cause")
    row = next(r for r in data["results"] if r["cause"] == "Adverse weather")
    assert row["minutes"] is None and row["power_cuts"] > 0 and data["meta"]["complete"] is False, data
    assert "warnings" not in call(live, "reliability", "--company", "Northpower", "--by-cause")[1]["meta"]

    whole = call(live, "reliability", "--company", "Nelson", "--year", "2025")[1]
    assert "warnings" not in whole["meta"], whole
    # A blank that leaves the causes matching the total was nil, so the sum still stands.
    same = call(recast("Nelson Electricity", "SAIDI", "Lightning", "NA", "2025"), "reliability", "--company", "Nelson", "--year", "2025")[1]
    assert same["results"] == whole["results"] and "warnings" not in same["meta"], same
    for amount in ("NA", "", "1"):  # blank, or simply wrong: the rest is not the unplanned total
        _, data = call(recast("Northpower", "SAIDI", "Adverse weather", amount), "reliability", "--company", "Northpower")
        row = data["results"][0]
        assert row["unplanned_minutes"] is None and row["planned_minutes"] == north["planned_minutes"] and row["minutes_without_power"] == 581.1, row
        assert row["unplanned_cuts_per_customer"] == north["unplanned_cuts_per_customer"] and "Northpower 2026" in data["meta"]["warnings"][0], data
    _, data = call(recast("Northpower", "SAIFI", "Adverse weather", "NA"), "compare", "Northpower", "Top Energy")
    assert data["results"][0]["unplanned_cuts_per_customer"] is None and "Northpower 2026" in data["meta"]["warnings"][0], data
    _, data = call(recast("Northpower", "SAIDI", "Planned interruption", "NA"), "reliability", "--company", "Northpower")
    assert (data["results"][0]["planned_minutes"], data["results"][0]["unplanned_minutes"]) == (None, None), data
    # Regression: causes up to 1% off the published total were said to add up to it. Northpower's come to 581.1.
    weather = next(r["minutes"] for r in call(live, "reliability", "--company", "Northpower", "--by-cause")[1]["results"] if r["cause"] == "Adverse weather")
    off = recast("Northpower", "SAIDI", "Adverse weather", str(weather - 4))
    _, data = call(off, "reliability", "--company", "Northpower", "--by-cause")
    said = data["meta"]["warnings"][0]
    assert data["meta"]["complete"] is False and "do not add up to the published total (577." in said and "581." in said, data["meta"]
    for argv in (("reliability", "--company", "Northpower"), ("compare", "Northpower", "Nelson")):
        _, data = call(off, *argv)
        assert abs(data["results"][0]["unplanned_minutes"] - (north["unplanned_minutes"] - 4)) < 0.11 and data["meta"]["complete"] is False, data
        assert "slightly out for Northpower 2026 (577." in data["meta"]["warnings"][0], data["meta"]
    # Regression: small totals were let through past 1%, and a gap that showed in the figures by cause was called complete.
    def gap(headline: float, total: float) -> tuple:
        entry = {"SAIFI": {"Planned interruption": 0.25, "Lightning": total - 0.25}, "power_cuts_per_customer": headline}
        return cli.split(entry, "SAIFI", False), cli.mismatch(entry, "SAIFI")
    # Regression: a gap of 2% passed without a word because it was smaller than rounding.
    assert gap(0.02, 0.0196) == (None, "0.0196 power cuts by cause, 0.0200 published"), gap(0.02, 0.0196)
    assert gap(0.0, 0.0)[1] == ""
    assert gap(0.9, 0.89) == (None, "0.8900 power cuts by cause, 0.9000 published"), gap(0.9, 0.89)  # Scanpower 2020, 1.1%
    assert gap(1.301, 1.305324) == (1.06, "1.3053 power cuts by cause, 1.3010 published")  # Alpine Energy 2017, 0.3%
    assert gap(1.301, 1.3014) == (1.05, "")
    # Rounding is not a gap.
    assert "warnings" not in call(recast("Northpower", "SAIDI", "Adverse weather", str(weather)), "reliability", "--company", "Northpower")[1]["meta"]
    # A blank or NA figure must be said, not left as a null in an answer marked complete.
    def no_profit(text: str) -> str:
        lines = text.split("\n")
        at = [i for i, line in enumerate(lines) if ",Summary data,Summary,Northpower,2026,ID,3(i),NA,Regulatory profit," in line]
        assert len(at) == 1, at
        cells = lines[at[0]].split(",")
        cells[lines[0].split(",").index("value")] = "NA"
        lines[at[0]] = ",".join(cells)
        return "\n".join(lines)

    assert "warnings" not in call(live, "finances", "--company", "Northpower")[1]["meta"]
    for argv in (("finances", "--company", "Northpower"), ("compare", "Northpower", "Top Energy")):
        _, data = call(source(no_profit), *argv)
        assert data["results"][0]["regulatory_profit_nzd"] is None and data["meta"]["complete"] is False, data
        assert "no regulatory_profit_nzd for Northpower 2026" in data["meta"]["warnings"][-1], data["meta"]
    print("[PASS] unplanned figures are left out when the causes do not add up to the total")

    code, data = call(live, "interruptions", "--company", "Northpower", "--cause", "vegetation")
    row = data["results"][0]
    assert (row["feeder"], row["customers_affected"], row["start"]) == ("Maungaturoto CB2", 1115, "2025-04-04 00:12"), row
    assert "explanation" not in row
    code, data = call(live, "interruptions", "--company", "Northpower", "--location", "hakaru")
    assert data["results"][0]["location"] == "Sample Road, Hakaru", "house numbers are dropped"
    code, data = call(live, "interruptions", "--company", "Northpower", "--limit", "3", "--sort", "largest")
    assert data["results"][0]["cause"] == "Human error" and data["meta"]["complete"] is False and data["meta"]["total"] == 11, data["meta"]
    code, data = call(live, "interruptions", "--company", "Northpower", "--from", "2030-01-01")
    assert code == 0 and data["results"] == [] and "does not prove" in data["meta"]["empty_note"]
    # Regression: dates wholly outside the file gave no rows and called that complete.
    for bounds, words in ((("--from", "2030-01-01"), "(from 2030-01-01)"), (("--to", "2020-01-01"), "(to 2020-01-01)"), (("--from", "2030-01-01", "--to", "2030-02-01"), "(from 2030-01-01 to 2030-02-01)")):
        meta = call(live, "interruptions", "--company", "Northpower", *bounds)[1]["meta"]
        assert meta["complete"] is False and "does not cover the time asked for " + words in meta["warnings"][0], meta
    for bounds in (("--from", "2024-01-01"), ("--to", "2026-06-30")):
        meta = call(live, "interruptions", "--company", "Northpower", *bounds)[1]["meta"]
        assert meta["complete"] is False and "to 2026-03-31" in meta["warnings"][0], meta
    assert "warnings" not in call(live, "interruptions", "--company", "Northpower", "--from", "2025-04-01", "--to", "2026-03-31")[1]["meta"]
    # Regression: an interruption with no start time was counted as falling inside any range of dates.
    no_start = source(lambda t: t.replace("2025/04/04 00:12:22", "NA"))
    for bounds, warned in ((("--from", "2025-04-01", "--to", "2025-04-30"), True), (("--from", "2026-01-01"), False), ((), False)):
        data = call(no_start, "interruptions", "--company", "Northpower", *bounds)[1]
        assert any(row["start"] is None for row in data["results"]) is (not bounds), (bounds, data["results"])
        assert any("no start time" in text for text in data["meta"].get("warnings", [])) is warned, (bounds, data["meta"])
    # Regression: an interruption of unknown size was called complete, and ranked as if nobody lost power.
    unknown = source(lambda t: t.replace("2025/04/04 02:13:00,0.5306044141572275,0.002931516100316174,191,34571", "NA,NA,NA,NA,NA"))
    year = ("--company", "Northpower", "--from", "2025-04-01")
    for extra, ranked in ((("--sort", "largest"), True), ((), False)):
        meta, results = (data := call(unknown, "interruptions", *year, *extra)[1])["meta"], data["results"]
        assert meta["complete"] is False and "of the 11 matching interruptions" in meta["warnings"][0] and "no end for 1" in meta["warnings"][0], meta
        assert "no customer_minutes_lost for 1; no minutes_added_to_company_average for 1" in meta["warnings"][0], meta
        assert any("cannot be ranked" in text for text in meta["warnings"]) is ranked and (results[-1]["customer_minutes_lost"] is None or not ranked), meta
    assert call(unknown, "interruptions", *year, "--cause", "vegetation")[1]["meta"].get("warnings") is None
    # Regression: each feeder of one interruption was ranked and counted as an interruption of its own.
    def also(*records: tuple[str, ...]):
        lines = "".join(f"Northpower,2026,900,NA,{name},{where},{feeder},{start},{end},0.5,0.01,{hit},{lost},Unplanned,Human error,removed,10a(i): Raw interruption data,10.11,Year end,S\n"
                        for name, where, feeder, start, end, hit, lost in records)
        return source(lambda t: t.rstrip("\n") + "\n" + lines if "interruption_identifier" in t else t)

    storm = also(("F-1-A", "Kamo", "Kamo CB1", "2025/06/01 10:00:00", "2025/06/01 12:00:00", "1000", "120000"),
                 ("F-1-A", "Tikipunga", "Tikipunga CB2", "2025/06/01 10:00:00", "2025/06/01 13:00:00", "1000", "150000"),
                 ("F-1-A", "Tikipunga", "Tikipunga CB2", "2025/06/01 10:00:00", "2025/06/01 13:00:00", "10", "1800"),
                 ("F-1-A", "Tikipunga", "Tikipunga CB2", "2025/06/01 10:00:00", "2025/06/01 13:00:00", "10", "1800"),
                 ("F-1-A", "Onerahi", "Onerahi CB3", "2025/09/01 10:00:00", "2025/09/01 11:00:00", "5", "300"),
                 ("NA", "Kamo", "Kamo CB1", "2025/06/02 10:00:00", "2025/06/02 11:00:00", "5", "300"),
                 ("NA", "Kamo", "Kamo CB1", "2025/06/02 10:00:00", "2025/06/02 11:00:00", "5", "300"))
    data = call(storm, "interruptions", "--company", "Northpower", "--sort", "largest")[1]
    top = data["results"][0]
    assert (top["interruption_id"], top["feeder"], top["location"], top["customers_affected"], top["customer_minutes_lost"], top["records"]) == (
        "F-1-A", "Kamo CB1; Tikipunga CB2", "Kamo; Tikipunga", 2020, 273600, 4), top
    assert (top["start"], top["end"], top["minutes_added_to_company_average"]) == ("2025-06-01 10:00", "2025-06-01 13:00", 2.0), top
    # The identifier used again in September is another interruption, and records without one stand alone.
    assert data["meta"]["total"] == 15 and data["meta"]["count_by_cause"]["Human error"] == 5 and "partly_matching" not in data["meta"], data["meta"]
    data = call(storm, "interruptions", "--company", "Northpower", "--feeder", "tikipunga")[1]
    row = data["results"][0]
    assert (row["customer_minutes_lost"], row["records"], row["records_in_whole_interruption"], row["whole_interruption_customer_minutes"]) == (153600, 3, 4, 273600), row
    assert data["meta"]["partly_matching"].startswith("1 of the 1 interruptions"), data["meta"]
    # Regression: the text table pointed to the whole total without showing it, and mixed causes had buckets of their own.
    out = io.StringIO()
    with mock.patch.object(support.nzfetch, "fetch_bytes", side_effect=lambda url, **_: (storm(url), "", url)), redirect_stdout(out):
        assert cli.main(["interruptions", "--company", "Northpower", "--feeder", "tikipunga"]) == 0
    assert "whole_interruption_customer_minutes" in out.getvalue().splitlines()[0] and "| 153600 | 3 | 4 | 273600" in out.getvalue(), out.getvalue()
    first, second = ("F-2-A", "Kamo", "Kamo CB1", "2025/06/01 10:00:00", "2025/06/01 12:00:00", "10", "1200"), ("F-3-A", "Kamo", "Kamo CB1", "2025/06/05 10:00:00", "2025/06/05 12:00:00", "10", "1200")
    pairs = also(first, first, second, second)
    def two_causes(url: str) -> bytes:
        body = pairs(url)
        if "10a_interruptions" not in url:
            return body
        lines = gzip.decompress(body).decode().splitlines(keepends=True)
        lines[-3], lines[-2] = (line.replace("Human error", "Wildlife") for line in lines[-3:-1])
        return gzip.compress("".join(lines).encode())
    data = call(two_causes, "interruptions", "--company", "Northpower", "--from", "2025-06-01", "--to", "2025-06-30")[1]
    assert {row["cause"] for row in data["results"]} == {"Human error; Wildlife", "Wildlife; Human error"}, data["results"]
    assert data["meta"]["count_by_cause"] == {"Human error": 2, "Wildlife": 2} and "2 of the 2" in data["meta"]["count_by_cause_note"], data["meta"]
    blank = also(("F-1-A", "Kamo", "Kamo CB1", "2025/06/01 10:00:00", "2025/06/01 12:00:00", "1000", "120000"), ("F-1-A", "Kamo", "Kamo CB1", "2025/06/01 10:00:00", "NA", "NA", "NA"))
    data = call(blank, "interruptions", "--company", "Northpower", "--sort", "largest")[1]
    row = data["results"][-1]
    assert (row["interruption_id"], row["end"], row["customers_affected"], row["customer_minutes_lost"]) == ("F-1-A", None, None, None) and not data["meta"]["complete"], row
    for bad in (["--feeder", "zzz"], ["--cause", "aliens"], ["--from", "2026-02-01", "--to", "2026-01-01"]):
        assert call(live, "interruptions", "--company", "Northpower", *bad)[0] == 2, bad
    print("[PASS] interruption filters, totals, empty answers and withheld details")

    code, data = call(live, "worst-feeders", "--company", "Northpower", "--measure", "cuts")
    assert [(r["rank"], r["feeder"]) for r in data["results"]] == [(1, "Ngunguru CB1032"), (2, "Maungaturoto CB2")]
    assert call(live, "worst-feeders", "--company", "Northpower", "--year", "2020")[0] == 2
    # Regression: only a blank value was named; a blank customer count, length or cause was left as a null.
    assert "warnings" not in data["meta"], data["meta"]

    def bare(text: str) -> str:
        lines = text.split("\n")
        names = lines[0].split(",")
        at = next(i for i, line in enumerate(lines) if line.startswith("Northpower,2026,NA,SAIFI"))
        cells = lines[at].split(",")
        for name in ("number_of_icps", "circuit_length_of_feeder", "most_common_cause"):
            cells[names.index(name)] = "NA"
        lines[at] = ",".join(cells)
        return "\n".join(lines)

    meta = call(source(bare), "worst-feeders", "--company", "Northpower", "--measure", "cuts")[1]["meta"]
    assert meta["complete"] is False and "of the 2 feeders, the source gives no most_common_cause for 1; no customers for 1; no length_km for 1." in meta["warnings"][0], meta
    # Regression: a company with no list at all for the year was said to have disclosed no worst feeders.
    def no_list(url: str) -> bytes:
        body = live(url)
        if "10vi_worst" not in url:
            return body
        text = gzip.decompress(body).decode()
        return gzip.compress("".join(line for line in text.splitlines(True) if not line.startswith("Northpower,2026,")).encode())

    code, data = call(no_list, "worst-feeders", "--company", "Northpower")
    assert code == 0 and data["results"] == [] and data["meta"]["complete"] is False and "empty_note" not in data["meta"], data
    # Regression: another measure's rows were taken as proof that this one was an empty list.
    no_cuts = source(lambda text: "".join(line for line in text.splitlines(True) if not line.startswith("Northpower,2026,NA,SAIFI")))
    meta = call(no_cuts, "worst-feeders", "--company", "Northpower", "--measure", "cuts")[1]["meta"]
    assert meta["complete"] is False and meta["total"] == 0 and "on this measure" in meta["warnings"][0], meta
    assert "no worst-feeder list from Northpower for 2026" in data["meta"]["warnings"][0] and "It has 2025" in data["meta"]["warnings"][0], data
    # A disclosure year that is missing only matters to a question about that year.
    def gap(url: str) -> bytes:
        body = live(url)
        if "10a_interruptions" not in url:
            return body
        text = gzip.decompress(body).decode()
        return gzip.compress("".join(line for line in text.splitlines(True) if not line.startswith("Top Energy,2026,")).encode())

    for bounds, whole in ((("--to", "2025-03-31"), True), ((), False)):
        code, data = call(gap, "interruptions", "--company", "Top Energy", *bounds)
        assert code == 0 and data["meta"]["complete"] is whole, (bounds, data["meta"])
    # Regression: a company's missing first year went unnoticed, because its own rows set where the file starts.
    # The fixture has 2025 rows for Top Energy but none for Northpower.
    for bounds, whole in ((("--to", "2026-03-31"), False), ((), False), (("--from", "2025-04-01"), True)):
        meta = call(live, "interruptions", "--company", "Northpower", *bounds)[1]["meta"]
        assert meta["complete"] is whole and (whole or "31 March 2025" in meta["warnings"][0]), (bounds, meta)
    print("[PASS] worst feeders keep the published rank")

    assert call(source(page="<html>EDB moved</html>"), "reliability")[0] == 6, "no link on the page"
    assert call(source(lambda t: t.replace("selection", "choice", 1)), "reliability")[0] == 6
    assert call(source(lambda t: t.replace("Regulatory profit", "Profit")), "reliability")[0] == 6
    assert call(source(lambda t: t.split("\n")[0] + "\n"), "reliability")[0] == 6
    assert call(source(squash=False), "reliability")[0] == 6, "a cut-off download is not a short list"
    assert call(source(lambda t: t.replace("2025/04/04 00:12:22", "4 April")), "interruptions", "--company", "Northpower")[0] == 6
    check_source_failures("reliability")
    print("[PASS] moved, changed, empty and cut-off files are errors")


if __name__ == "__main__":
    run()
