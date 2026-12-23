#!/usr/bin/env python3
"""Deterministic contract checks over trimmed real council rows. Offline."""
from __future__ import annotations

import copy
import io
import json
import re
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402

FIXTURE = json.loads((SKILL / "tests" / "fixtures" / "source-sample.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 22, 3, 0, tzinfo=timezone.utc)
OPEN_CLAIM = re.compile(r"\b(is|are|appears?|seems?) (likely |probably )?open\b", re.I)


class Server:
    def __init__(self, page_size: int = 2000, fail: dict[str, Exception] | None = None):
        self.data = copy.deepcopy(FIXTURE["councils"])
        self.page_size = page_size
        self.fail = fail or {}
        self.reopened = ""
        self.queries: list[dict[str, str]] = []
        self.urls: list[str] = []

    def __call__(self, url: str, **kwargs: object) -> tuple[bytes, str, str]:
        assert kwargs["allowed_hosts"] == cli.ALLOWED_HOSTS and kwargs["timeout"] == 10
        self.urls.append(url)
        parts = urllib.parse.urlsplit(url)
        base, params = parts._replace(query="").geturl(), dict(urllib.parse.parse_qsl(parts.query))
        for key, spec in cli.COUNCILS.items():
            if not base.startswith(spec["url"]):
                continue
            if key in self.fail:
                raise self.fail[key]
            if base == spec["url"]:
                return json.dumps(self.data[key]["layer"]).encode(), "application/json", url
            self.queries.append(params)
            features = self.data[key].get("raw") or self.data[key]["features"]
            if params.get("returnIdsOnly"):
                return json.dumps({"objectIds": [f["attributes"][spec["id"]] for f in features]}).encode(), "application/json", url
            offset = int(params["resultOffset"])
            if offset and self.reopened == key:  # the first road is taken off the list before the second page is read
                self.reopened = ""
                del features[0]
            page = features[offset:offset + self.page_size]
            body = {"features": page, "exceededTransferLimit": offset + len(page) < len(features)}
            return json.dumps(self.data[key].get("body", body)).encode(), "application/json", url
        raise AssertionError("unexpected request " + url)


def invoke(*argv: str, server: Server | None = None, now: datetime = NOW, machine: bool = True):
    stdout = io.StringIO()
    server = server or Server()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", server), mock.patch.object(cli, "now", return_value=now), \
            redirect_stdout(stdout), redirect_stderr(stdout):
        code = cli.main([*argv, "--json"] if machine else list(argv))
    return code, json.loads(stdout.getvalue()) if machine else stdout.getvalue()


def check(condition: bool, message: object) -> None:
    if not condition:
        raise AssertionError(message)


def rows_by_road(payload: dict) -> dict[str, dict]:
    return {row["road"]: row for row in payload["results"]}


def check_empty_answers() -> None:
    """An empty answer names every council checked and never says a road is open."""
    for argv in (["--road", "Queen Street"], ["--council", "gisborne", "--road", "Queen Street"],
                 ["--near", "168.0,-46.0"], ["--council", "gisborne", "--status", "planned"]):
        code, payload = invoke("closures", *argv)
        check(code == 0 and payload["results"] == [], payload)
        first = payload["meta"]["warnings"][0]
        names = ["Gisborne"] if "gisborne" in argv else ["Tararua", "Gisborne", "Waitaki"]
        check(all(name in first for name in names) and "does not mean any road is open" in first, first)
        check([c["checked"] for c in payload["meta"]["coverage"]] == [True] * len(names), payload["meta"])
        check("state highways" in payload["meta"]["not_covered"], "state highways not ruled out")
        _code, words = invoke("closures", *argv, machine=False)
        check("does not mean any road is open" in words and not OPEN_CLAIM.search(words.replace(cli.NOT_LISTED, "")), words)
    # The same holds when the council's own list is empty.
    server = Server()
    server.data["waitaki"]["features"] = []
    _code, payload = invoke("closures", "--council", "waitaki", server=server)
    check("does not mean any road is open" in payload["meta"]["warnings"][0], payload)
    # And a found road does not vouch for the others.
    _code, payload = invoke("closures", "--road", "burgess rd")
    check(len(payload["results"]) == 1 and any("not confirmed open" in w for w in payload["meta"]["warnings"]), payload)


def check_rows() -> None:
    code, payload = invoke("closures")
    rows = rows_by_road(payload)
    check(code == 0 and len(payload["results"]) == 9 and not payload["meta"]["partial"], payload["meta"])
    check(rows["TAHUOKARETU RD"]["category"] == "heavy" and rows["TAHUOKARETU RD"]["council_updated_on"] == "2026-07-14", rows["TAHUOKARETU RD"])
    check(rows["MAKAIRO RD EAST"]["category"] == "closed" and rows["MAKAIRO RD EAST"]["old_entry"], "an entry from 2023 was not flagged")
    check("\N{REPLACEMENT CHARACTER}" in rows["RAWHITI ST"]["description"] and "â" not in rows["RAWHITI ST"]["description"], "damaged text was not marked")
    check(rows["Burgess Road"]["description_cut_short"] and rows["Burgess Road"]["council_updated_on"] == "2026-12-17", rows["Burgess Road"])
    check(rows["Utting Road"]["category"] == "heavy" and "description_cut_short" not in rows["Utting Road"], rows["Utting Road"])
    planned = rows["BRIDGE ROAD"]
    check(planned["category"] == "planned" and planned["starts"] == "2027-01-13T07:00+13:00" and
          planned["expected_end"] == "2027-01-13T17:00+13:00", "NZ times are wrong or a future closure looks current")
    check(any("planned closures may be lifted" in w for w in payload["meta"]["warnings"]), "planned caveat missing")
    for row in payload["results"]:
        check(row["licence"] and row["source_url"].startswith("https://") and row["latest_data"].endswith("Z"), row)
    check(rows["BEACH ROAD"]["licence"] == "CC BY-SA 4.0", "share-alike licence lost")
    for spelling in ("Tahuokaretu Road", "tahuokaretu", "TAHUOKARETU RD"):
        check(len(invoke("closures", "--road", spelling)[1]["results"]) == 1, spelling)
    # Regression: Short Street closes too, but the council files the entry under Bridge Road.
    _code, payload = invoke("closures", "--council", "waitaki", "--road", "Short St")
    check([(r["road"], r["road_named_in"]) for r in payload["results"]] == [("BRIDGE ROAD", "description")], payload["results"])
    check(any("filed under another road" in w for w in payload["meta"]["warnings"]), payload["meta"])
    # Regression: Tararua's notes were dropped when it also gave an issue, and "Main Road" matched "Domain Road".
    server = Server()
    entry = server.data["tararua"]["features"][0]["attributes"]
    entry.update(road_name="Domain Road", issue="Washout", notes="Pahiatua Track also closed at the junction")
    _code, payload = invoke("closures", "--council", "tararua", "--road", "Pahiatua Track", server=server)
    check([(r["road"], r["description"], r["other_notes"], r["road_named_in"]) for r in payload["results"]]
          == [("Domain Road", "Washout", "Pahiatua Track also closed at the junction", "other_notes")], payload["results"])
    # Regression: an old "Road closed" note was joined to the newer issue, as if both were the current restriction.
    entry.update(issue="Road open to Light vehicles only.", notes="Road closed due to slip - 15/02/2023")
    row = next(r for r in invoke("closures", "--council", "tararua", server=server)[1]["results"] if r["road"] == "Domain Road")
    check(row["description"] == "Road open to Light vehicles only." and row["other_notes"].startswith("Road closed"), row)
    shown = invoke("closures", "--council", "tararua", "--road", "Domain Road", server=server, machine=False)[1]
    check("may be from an earlier stage: Road closed" in shown and "go by council_status" in shown, shown)
    for issue, notes in (("", "Slip"), ("Slip", " "), ("Slip", "Slip")):
        entry.update(issue=issue, notes=notes)
        row = next(r for r in invoke("closures", "--council", "tararua", server=server)[1]["results"] if r["road"] == "Domain Road")
        check(row["description"] == "Slip" and "other_notes" not in row, row)
    entry.update(issue="Washout", notes="Pahiatua Track also closed at the junction")
    for asked, found in (("Main Road", 0), ("Domain Road", 1), ("Domain", 1)):
        check(len(invoke("closures", "--council", "tararua", "--road", asked, server=server)[1]["results"]) == found, asked)
    # Regression: a longer name was given as the road itself, so a closure could be pinned on the wrong road.
    for asked, how in (("Makairo Road", "longer_road_name"), ("Makairo", "longer_road_name"), ("Makairo Rd East", "road")):
        _code, payload = invoke("closures", "--council", "tararua", "--road", asked)
        check([(r["road"], r["road_named_in"]) for r in payload["results"]] == [("MAKAIRO RD EAST", how)], (asked, payload["results"]))
        check(("not an exact match" in payload["meta"]["warnings"][0] and "MAKAIRO RD EAST" in payload["meta"]["warnings"][0]) == (how != "road"), payload["meta"])
    check("not an exact match" in invoke("closures", "--road", "Makairo Road", machine=False)[1], "the text answer hides the near match")
    for filed, how in (("Murphy Street Extension", "longer_road_name"), ("MURPHY ST", "road"), ("Hill Road / Murphy St", "road"), ("Hill Rd and Murphy Street", "road")):
        check(cli.names_road("Murphy Street", {"road": filed, "description": "", "between": "", "section": ""}) == how, filed)
    # Regression: the named ends of a closure were left out of the text unless the search had matched them.
    entry.update(start_name="Domain Road", end_name="End of road")
    for extra in ((), ("--road", "Domain Road")):
        _code, shown = invoke("closures", "--council", "tararua", *extra, server=server, machine=False)
        check("between Domain Road and End of road" in shown, shown)
    _code, payload = invoke("closures", "--road", "Nowhere Road")
    check(payload["results"] == [] and any("cut short" in w for w in payload["meta"]["warnings"]), payload["meta"])
    _code, payload = invoke("closures", "--near", "176.35,-40.41", "--radius", "5000")
    check([r["road"] for r in payload["results"]] == ["TAHUOKARETU RD"] and payload["results"][0]["distance_m"] < 1000, payload["results"])


def check_untrusted_values() -> None:
    server = Server()
    server.data["tararua"]["features"][0]["attributes"].update(Road_Statu="ZZ", Stats_Text="Something new")
    server.data["waitaki"]["features"][0]["attributes"].update(isReopen=1)
    server.data["gisborne"]["features"][0]["attributes"].update(update_date=None, added_on=None)
    server.data["gisborne"]["features"][1]["geometry"] = None
    _code, payload = invoke("closures", server=server)
    rows = rows_by_road(payload)
    check(rows["RAWHITI ST"]["category"] == "unknown" and rows["RAWHITI ST"]["council_status"] == "Something new",
          "an unknown status was guessed")
    check("BEACH ROAD" not in rows and any("marked reopened are left out" in w for w in payload["meta"]["warnings"]), "reopened row kept or hidden silently")
    check(rows["Burgess Road"]["old_entry"] and rows["Burgess Road"]["council_updated_on"] is None, "an undated row looked fresh")
    _code, payload = invoke("closures", "--near", "178.0,-38.6", server=server)
    check(any("1 entries have no location" in w for w in payload["meta"]["warnings"]), payload["meta"]["warnings"])
    # Staff columns exist upstream but are never requested or returned.
    names = {f["name"] for f in FIXTURE["councils"]["tararua"]["layer"]["fields"]}
    check({"added_by", "chgd_by"} <= names, "fixture no longer shows the staff columns")
    server = Server()
    for feature in server.data["tararua"]["features"]:
        feature["attributes"].update(added_by="staffname", chgd_by="staffname")
    _code, payload = invoke("closures", server=server)
    check("staffname" not in json.dumps(payload) and all("_by" not in q["outFields"] for q in server.queries), "staff name leaked")


def check_failures() -> None:
    down = cli.nzfetch.FetchError("down")
    code, payload = invoke("closures", "--road", "Burgess", server=Server(fail={"waitaki": down}))
    check(code == 0 and payload["meta"]["partial"] and "could not check Waitaki" in payload["meta"]["warnings"][0], payload["meta"])
    code, payload = invoke("closures", "--road", "Queen", server=Server(fail={"waitaki": down}))
    check(payload["meta"]["partial"] and "Waitaki" not in payload["meta"]["warnings"][0], "an unchecked council was listed as checked")
    code, payload = invoke("closures", "--council", "waitaki", server=Server(fail={"waitaki": down}))
    check(code == 5 and payload["results"] == [] and payload["error"]["code"] == 5, payload)
    walls = {key: cli.nzfetch.Blocked("wall") for key in cli.COUNCILS}
    check(invoke("closures", server=Server(fail=walls))[0] == 4, "every council blocked must fail")
    # Second page, a stopped list, a renamed column, a bad date and an ArcGIS error in a 200 body.
    code, payload = invoke("closures", server=Server(page_size=1))
    check(code == 0 and len(payload["results"]) == 9, "later pages were dropped")
    for change in ("column", "date", "error", "short", "nolist", "nosync"):
        server = Server()
        tararua = server.data["tararua"]
        if change == "column":
            tararua["layer"]["fields"] = [f for f in tararua["layer"]["fields"] if f["name"] != "Road_Statu"]
        elif change == "date":
            tararua["features"][0]["attributes"]["chgd_on"] = "2026-31-31"
        elif change == "error":
            tararua["body"] = {"error": {"code": 400}}
        elif change == "short":
            tararua["body"] = {"features": [], "exceededTransferLimit": True}
        elif change == "nolist":
            tararua["body"] = {"count": 0}
        else:
            tararua["layer"]["editingInfo"] = {}
        code, payload = invoke("closures", "--council", "tararua", server=server)
        check(code == 6 and payload["results"] == [], f"{change}: {payload}")
    server = Server(page_size=1)
    server.data["tararua"]["features"][1] = server.data["tararua"]["features"][0]
    code, payload = invoke("closures", "--council", "tararua", server=server)
    check(code == 5 and payload["results"] == [], f"one road sent twice and another left out: {payload}")
    server = Server(page_size=1)
    server.reopened = "gisborne"
    code, payload = invoke("closures", "--council", "gisborne", server=server)
    check(code == 5 and payload["results"] == [], f"a road left out without a repeat: {payload}")
    server = Server(page_size=1)
    code, payload = invoke("closures", "--council", "gisborne", server=server)
    check(code == 0, payload)
    check(len(set(server.urls)) == len(server.urls) > 3, f"a repeated address can be answered from a saved copy: {server.urls}")
    _code, payload = invoke("closures", now=datetime(2027, 1, 5, tzinfo=timezone.utc))
    check(payload["meta"]["partial"] and any(w.startswith("stale:") for w in payload["meta"]["warnings"]), "a stopped feed looked current")


def check_input() -> None:
    for argv, words in ((["--council", "Whangarei"], "not covered"), (["--road", "SH2"], "nz-road-closures"),
                        (["--road", "State Highway 35"], "nzta-highway-info"), (["--road", " "], "needs a road name"),
                        (["--radius", "100"], "needs --near"), (["--near=-38.6,178.0"], "longitude"),
                        (["--status", "open"], "invalid choice")):
        server = Server()
        code, payload = invoke("closures", *argv, server=server)
        check(code == 2 and words in payload["error"]["message"] and not server.queries, f"{argv}: {payload}")
    check(invoke("closures", "--council", "Tararua District Council")[0] == 0, "full council name refused")
    code, payload = invoke("sources")
    check(code == 0 and [r["council"] for r in payload["results"]] == ["tararua", "gisborne", "waitaki"], payload)


def main() -> int:
    result = audit_skill(SKILL)
    if result["ok"]:
        for step in (check_empty_answers, check_rows, check_untrusted_values, check_failures, check_input):
            step()
            result["checks"].append(step.__name__)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
