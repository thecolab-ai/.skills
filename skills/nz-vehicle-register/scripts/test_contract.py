#!/usr/bin/env python3
"""Deterministic contract checks, including proof that no individual vehicle can be output. Offline."""
from __future__ import annotations

import io
import json
import re
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402

FIXTURE = json.loads((SKILL / "tests" / "fixtures" / "source-sample.json").read_text(encoding="utf-8"))
# Columns that could point to one vehicle or its owner's address.
IDENTIFYING = {"OBJECTID", "VIN11", "CHASSIS7", "ENGINE_NUMBER", "POSTCODE", "SUBMODEL", "INDUSTRY_MODEL_CODE",
               "MVMA_MODEL_CODE", "ROAD_TRANSPORT_CODE"}
SECRET = "SECRET-"


def vehicle(count: int, **values: object) -> list[dict]:
    base = {"MAKE": "NISSAN", "MODEL": "LEAF", "VEHICLE_YEAR": 2015, "MOTIVE_POWER": "ELECTRIC", "TLA": "TAUPO DISTRICT",
            "VEHICLE_TYPE": "PASSENGER CAR/VAN", "IMPORT_STATUS": "USED",
            "FIRST_NZ_REGISTRATION_YEAR": 2025, "FIRST_NZ_REGISTRATION_MONTH": 6}
    secrets = {name: SECRET + name for name in IDENTIFYING}
    return [{**base, **values, **secrets} for _ in range(count)]


# Synthetic rows. Identifying columns hold a marker, so a leak anywhere in the output is easy to see.
REGISTER = [
    *vehicle(8), *vehicle(1, VEHICLE_YEAR=2011),
    *vehicle(6, MAKE="TOYOTA", MODEL="COROLLA", MOTIVE_POWER="PETROL HYBRID", TLA="AUCKLAND", IMPORT_STATUS="NEW",
             FIRST_NZ_REGISTRATION_YEAR=2026, FIRST_NZ_REGISTRATION_MONTH=11),
    *vehicle(5, MAKE="TOYOTA", MODEL="AQUA", MOTIVE_POWER="PETROL ELECTRIC HYBRID", TLA="AUCKLAND"),
    *vehicle(7, MAKE="MITSUBISHI", MODEL="OUTLANDER", MOTIVE_POWER="PLUGIN PETROL HYBRID", TLA="WELLINGTON CITY"),
    *vehicle(1, MAKE="TRAILER", MODEL="O'BRIEN HOME BUILT", MOTIVE_POWER=None, TLA=None, VEHICLE_TYPE="TRAILER/CARAVAN"),
]
RUC = [{"rucYear": y, "rucMonth": m, "region": "Waikato Region", "territorialAuthority": "TAUPO DISTRICT",
        "motivePower": f, "vehicleType": t, "licenceType": "DISTANCE", "rucWeightGroup": "0 to 3500kg",
        "totalKmPurchased": km, "rucLicencesPurchased": 2, "totalAmountPurchased": 76.5}
       for y, m, f, t, km in (("2025", "December", "ELECTRIC", "PASSENGER CAR/VAN", 1000),
                              ("2026", "October", "ELECTRIC", "PASSENGER CAR/VAN", 3000),
                              ("2026", "November", "ELECTRIC", "PASSENGER CAR/VAN", 4000),
                              ("2026", "November", None, "TRAILER/CARAVAN", 9000))]
CAR, BIKE = "Motor Cars And Light Motor Vehicles", "Motorcycles, Moped Or Atv"
LICENCES = [{"financialYear": y, "region": "Waikato Region", "licenceClass": c, "licenceStage": "Full",
             "ageGroup": "25-29", "licenceCount": n}
            for y, c, n in (("24/25", CAR, 90), ("25/26", CAR, 100), ("25/26", BIKE, 10))]
TESTS = [{"testYear": y, "region": "WAIKATO REGION", "testType": t, "ageGroup": "16-24 years",
          "testCount": a, "passCount": p, "failCount": a - p, "passRate": p / a}
         for y, t, a, p in (("2025", "RESTRICTED", 100, 60), ("2025", "RESTRICTED", 10, 9), ("2025", "LEARNER", 50, 40),
                            ("2024", "RESTRICTED", 10, 1))]
ROWS = {"register": REGISTER, "ruc": RUC, "licences": LICENCES, "pass-rates": TESTS}


class Server:
    """A small stand-in for ArcGIS: the real descriptions, and grouped totals over the synthetic rows."""

    def __init__(self, **broken: object):
        self.queries: list[tuple[str, dict[str, str]]] = []
        self.broken = broken

    def __call__(self, url: str, **kwargs: object) -> tuple[bytes, str, str]:
        assert kwargs["allowed_hosts"] == cli.ALLOWED_HOSTS and kwargs["timeout"] == cli.TIMEOUT_SECONDS
        parts = urllib.parse.urlsplit(url)
        params = dict(urllib.parse.parse_qsl(parts.query))
        return json.dumps(self.answer(parts._replace(query="").geturl(), params)).encode(), "application/json", url

    def answer(self, url: str, params: dict[str, str]) -> dict:
        for key, data in FIXTURE["datasets"].items():
            if url == cli.ITEM_URL + data["item"]["id"]:
                return {**data["item"], **self.broken.get("item", {})}
            base = data["item"]["url"]
            if url == base:
                return data["service"]
            if url.startswith(base + "/") and url.endswith("/query"):
                self.queries.append((key, params))
                reply = self.broken.get("query") or self.query(ROWS[key], params)
                return self.broken["alter"](params, reply) if "alter" in self.broken else reply
            if url.startswith(base + "/"):
                dropped = self.broken.get("drop")
                return {**data["layer"], "fields": [f for f in data["layer"]["fields"] if f["name"] != dropped]}
        raise AssertionError("unexpected request " + url)

    def query(self, rows: list[dict], params: dict[str, str]) -> dict:
        tests = []
        for clause in ([] if params["where"] == "1=1" else re.split(r" AND (?=\w+ (?:=|IN) )", params["where"])):
            column, operator, rest = re.fullmatch(r"(\w+) (=|IN) (.+)", clause).groups()
            values = [v.replace("''", "'") if v else int(n) for v, n in
                      re.findall(r"'((?:[^']|'')*)'|(\d+)", rest)]
            tests.append((column, values))
        kept = [row for row in rows if all(row[column] in values for column, values in tests)]
        by = params["groupByFieldsForStatistics"].split(",") if "groupByFieldsForStatistics" in params else []
        groups: dict[tuple, list[dict]] = {} if by else {(): kept}
        for row in kept if by else []:
            groups.setdefault(tuple(row[name] for name in by), []).append(row)
        features = []
        for key, members in groups.items():
            attributes: dict[str, object] = dict(zip(by, key))
            for stat in json.loads(params["outStatistics"]):
                column = stat["onStatisticField"]
                attributes[stat["outStatisticFieldName"]] = (len(members) if stat["statisticType"] == "count" else
                                                             sum(m[column] for m in members) if members else None)
            attributes.update(self.broken.get("extra", {}))
            features.append({"attributes": attributes})
        features.sort(key=lambda f: -f["attributes"].get("total_0", 0) if f["attributes"].get("total_0") else 0)
        cap = min(int(params.get("resultRecordCount", 2000)), self.broken.get("cap", 2000))
        return {"features": features[:cap], **({"exceededTransferLimit": True} if len(features) > cap else {})}


def invoke(*argv: str, server: Server | None = None, today: date = date(2026, 12, 22)) -> tuple[int, dict, str, Server]:
    server = server or Server()
    stdout = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", server), mock.patch.object(cli, "nz_today", return_value=today), \
            redirect_stdout(stdout), redirect_stderr(stdout):
        code = cli.main([*argv, "--json"])
    text = stdout.getvalue()
    return code, json.loads(text), text, server


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def check_no_individual_records() -> None:
    register = cli.DATASETS["register"]
    real_columns = {f["name"] for f in FIXTURE["datasets"]["register"]["layer"]["fields"]}
    check(IDENTIFYING <= real_columns, "the identifying columns no longer match the real register")
    check(not IDENTIFYING & set(register["fields"].values()), "an identifying column can be requested")

    runs = [["fleet"], ["fleet", "--make", "nissan", "--model", "leaf"], ["sources"]]
    names = list(register["fields"])
    runs += [["fleet", "--by", name] for name in names]
    runs += [["fleet", "--by", f"{a},{b}"] for a in names for b in names if a != b]
    runs += [["registrations", "--year", "2025", "--by", name] for name in names]
    # A filter so narrow that it matches one vehicle, then every way to break that match down.
    narrow = ["fleet", "--make", "nissan", "--council", "taupo", "--vehicle-year", "2011"]
    runs += [narrow, *[[*narrow, "--by", f"{a},{b}"] for a in names for b in names if a != b]]
    for argv in runs:
        code, payload, text, server = invoke(*argv)
        check(code == 0, f"{argv}: {payload}")
        check(SECRET not in text, f"{argv} leaked an identifying value")
        for key, params in server.queries:
            check("outStatistics" in params and "outFields" not in params and params["returnGeometry"] == "false",
                  f"{argv} asked {key} for rows instead of totals")
            check(not any(column in params["where"] + params.get("groupByFieldsForStatistics", "") for column in IDENTIFYING),
                  f"{argv} used an identifying column")
        if argv[0] != "sources":
            for row in payload["results"]:
                check(set(row) <= {*names, "vehicles"} and "vehicles" in row, f"{argv} returned an unexpected field: {row}")
                check(len(row) == 1 or row["vehicles"] >= cli.MIN_GROUP, f"{argv} described fewer than {cli.MIN_GROUP} vehicles: {row}")
    code, payload, _text, _server = invoke(*narrow, "--by", "model")
    check(payload["results"] == [] and payload["meta"]["total_vehicles"] == 1 and
          payload["meta"]["vehicles_not_in_rows"] == 1 and payload["meta"]["small_groups_left_out"],
          "a single vehicle was broken down, or left out without saying so")

    # Every real column that is not on the list is refused, by any spelling, before a register query is made.
    for column in sorted(real_columns - set(register["fields"].values())):
        for spelling in (column, column.lower(), f"make,{column}", f"{column} "):
            code, payload, _text, server = invoke("fleet", f"--by={spelling}")
            check(code == 2 and payload["results"] == [] and not server.queries, f"--by {spelling} was accepted")
    for flag in ("--plate", "--vin", "--where", "--fields", "--postcode"):
        check(invoke("fleet", flag, "ABC123")[0] == 2, f"{flag} was accepted")
    code, payload, _text, _server = invoke("fleet", "--by", "make,model,year")
    check(code == 2, "three-way breakdown was accepted")
    # Quotes stay inside the value, so a filter cannot rewrite the query.
    code, payload, text, server = invoke("fleet", "--model", "X' OR VIN11 LIKE 'S")
    check(code == 2 and SECRET not in text and "MODEL = 'X'' OR VIN11 LIKE ''S'" in server.queries[-1][1]["where"], "a quote escaped its value")
    # If the server ever ignores the totals request and sends rows, or adds columns, nothing passes through.
    rows = {"features": [{"attributes": dict(REGISTER[0])}]}
    for argv in (["fleet"], ["fleet", "--by", "make"], ["registrations", "--year", "2025"]):
        code, payload, text, _server = invoke(*argv, server=Server(query=rows))
        check(code == 6 and payload["results"] == [] and SECRET not in text, f"{argv} passed on raw rows")
    code, payload, text, _server = invoke("fleet", "--by", "make", server=Server(extra={"VIN11": SECRET, "PLATE": SECRET}))
    check(code == 0 and SECRET not in text, "an extra column reached the output")


def check_register() -> None:
    code, payload, _text, _server = invoke("fleet", "--make", "Nissan", "--model", "leaf", "--council", "Taupō")
    check(code == 0 and payload["results"] == [{"vehicles": 9}], payload)
    meta = payload["meta"]
    check(meta["latest_data"] == "2026-11" and meta["licence"] == "CC BY 4.0" and "MVR_Mar26" in meta["source_url"]
          and meta["retrieved_at"].endswith("Z"), meta)
    check(invoke("fleet", "--fuel", "hybrid")[1]["results"][0]["vehicles"] == 11, "hybrid must cover both hybrid codes only")
    check(invoke("fleet", "--fuel", "plug-in-hybrid")[1]["results"][0]["vehicles"] == 7, "plug-in hybrid group is wrong")
    check(invoke("fleet", "--fuel", "petrol hybrid")[1]["results"][0]["vehicles"] == 6, "an exact code was widened")
    _code, payload, _text, _server = invoke("fleet", "--by", "make", "--top", "1")
    check(payload["results"] == [{"make": "TOYOTA", "vehicles": 11}] and payload["meta"]["truncated"] and
          payload["meta"]["vehicles_not_in_rows"] == len(REGISTER) - 11, payload["meta"])
    # Past the server's group cap, the total comes from its own query and the rest is still counted.
    _code, payload, _text, _server = invoke("fleet", "--by", "make", "--top", "1", server=Server(cap=2))
    check(payload["results"] == [{"make": "TOYOTA", "vehicles": 11}] and payload["meta"]["total_vehicles"] == len(REGISTER), payload)
    check(any("trailers" in w for w in invoke("fleet")[1]["meta"]["warnings"]), "trailers in the count were not mentioned")

    for argv, words in ((["--make", "Nisan"], "similar: NISSAN"), (["--make", "Nissan", "--model", "leef"], "NISSAN LEEF"),
                        (["--council", "Hobbiton"], "unknown council"), (["--fuel", "steam"], "PETROL"),
                        (["--type", "van"], "choose one"), (["--vehicle-year", "1901"], "1901"), (["--make", "%"], "printable")):
        code, payload, _text, _server = invoke("fleet", *argv)
        check(code == 2 and words in payload["error"]["message"], f"{argv}: {payload}")
    # A real zero: both values exist, but not together.
    code, payload, _text, _server = invoke("fleet", "--make", "nissan", "--model", "leaf", "--council", "auckland")
    check(code == 0 and payload["results"] == [{"vehicles": 0}], payload)

    code, payload, _text, _server = invoke("registrations", "--year", "2026", "--import-status", "new")
    check(code == 0 and payload["results"] == [{"registration-month": 11, "vehicles": 6}] and
          any("part year: January to November" in w for w in payload["meta"]["warnings"]) and
          any("undercounts" in w for w in payload["meta"]["warnings"]), payload)
    for argv in (["--year", "2026", "--month", "12"], ["--year", "2027"]):
        code, payload, _text, _server = invoke("registrations", *argv)
        check(code == 2 and "newest month is 2026-11" in payload["error"]["message"], "an unpublished month looked like zero")
    warnings = invoke("fleet", today=date(2027, 6, 1))[1]["meta"]["warnings"]
    check(any(w.startswith("stale:") for w in warnings), "old data was not flagged")


def check_other_tables() -> None:
    code, payload, _text, _server = invoke("ruc")
    check(code == 0 and payload["results"][0]["km_purchased"] == 13000 and payload["meta"]["period"] == "2026-11/2026-11" and
          any("bought" in w for w in payload["meta"]["warnings"]), payload)
    _code, payload, _text, _server = invoke("ruc", "--year", "2026", "--fuel", "electric", "--by", "month")
    check([(r["month"], r["km_purchased"]) for r in payload["results"]] == [("October", 3000), ("November", 4000)] and
          any("part year" in w for w in payload["meta"]["warnings"]), payload)
    for argv in (["--year", "2026", "--month", "12"], ["--year", "2019"], ["--month", "5"], ["--council", "nowhere"]):
        check(invoke("ruc", *argv)[0] == 2, f"ruc {argv} was accepted")

    _code, payload, _text, _server = invoke("licences")
    check(payload["results"] == [{"holders": 100}] and payload["meta"]["period"] == "25/26",
          "licence years or classes were added together")
    _code, payload, _text, _server = invoke("licences", "--by", "class", "--year", "2025/26")
    check(len(payload["results"]) == 2 and any("do not add" in w for w in payload["meta"]["warnings"]), payload)
    check([r["holders"] for r in invoke("licences", "--by", "year")[1]["results"]] == [90, 100], "years out of order")
    check(invoke("licences", "--year", "2031/32")[0] == 2, "unknown licence year accepted")

    _code, payload, _text, _server = invoke("pass-rates", "--region", "waikato", "--test", "restricted")
    check(payload["results"] == [{"tests": 110, "passes": 69, "fails": 41, "pass_rate": 0.6273}], payload)
    _code, payload, _text, _server = invoke("pass-rates")
    check({r["test"] for r in payload["results"]} == {"RESTRICTED", "LEARNER"}, "test types were mixed")


def check_failures() -> None:
    cases = (
        (Server(drop="TLA"), 6, "no longer has: TLA"),
        (Server(item={"url": "https://example.invalid/x/FeatureServer"}), 6, "no longer points"),
        (Server(query={"error": {"code": 400}}), 6, "rejected"),
        (Server(query={"error": {"code": 499}}), 4, "refused"),
        (Server(query={"error": {"code": 504}}), 5, "unavailable"),
        (Server(query={"features": []}), 6, ""),
        (Server(query={"count": 3}), 6, "no totals"),
    )
    for server, expected, words in cases:
        code, payload, _text, _server = invoke("fleet", server=server)
        check(code == expected and payload["results"] == [] and words in payload["error"]["message"], payload)

    def raises(error: Exception):
        def fail(*_args: object, **_kwargs: object) -> None:
            raise error
        return fail

    limited = cli.nzfetch.RateLimited("limited")
    limited.retry_after = "30"
    for error, expected in ((limited, 4), (cli.nzfetch.Blocked("wall"), 4), (cli.nzfetch.FetchError("down"), 5)):
        code, payload, _text, _server = invoke("fleet", server=raises(error))  # type: ignore[arg-type]
        check(code == expected and payload["results"] == [], payload)
        check(expected != 4 or error is not limited or payload["error"]["retry_after"] == "30", "Retry-After was lost")


def check_missing_totals() -> None:
    """A total the source left out is an error. A zero is reported only when the source says zero."""
    commands = {"fleet": [["fleet"], ["fleet", "--make", "nissan", "--model", "leaf"], ["registrations", "--year", "2025", "--month", "6"]],
                "ruc": [["ruc"], ["ruc", "--by", "region"]],
                "licences": [["licences", "--stage", "full"]],
                "pass-rates": [["pass-rates", "--test", "restricted"]]}

    def change(edit, *, grouped: bool | None = False):
        """Edit the answers' attributes, leaving the period and value lookups (grouped) alone by default."""
        def alter(params: dict[str, str], reply: dict) -> dict:
            if grouped in (None, "groupByFieldsForStatistics" in params):
                return {"features": [{"attributes": edit(dict(f["attributes"]))} for f in reply["features"]]}
            return reply
        return alter

    def without(name: str):
        return lambda attributes: {k: v for k, v in attributes.items() if k != name}

    def null(name: str):
        return lambda attributes: {k: None if k == name else v for k, v in attributes.items()}

    cases = [(argv, edit) for argvs in commands.values() for argv in argvs
             for edit in (lambda _a: {}, without("total_0"), null("total_0"))]
    cases += [(argv, edit(f"total_{i}")) for argv in (["ruc"], ["pass-rates", "--test", "restricted"])
              for i in (1, 2) for edit in (without, null)]
    for argv, edit in cases:
        code, payload, _text, _server = invoke(*argv, server=Server(alter=change(edit)))
        check(code == 6 and payload["results"] == [], f"{argv} accepted a missing total: {payload}")
    code, payload, _text, _server = invoke("pass-rates", server=Server(alter=lambda p, r: change(without("total_1"), grouped=True)(p, r)
                                           if "testType" in p.get("groupByFieldsForStatistics", "") else r))
    check(code == 6, f"a group without its pass count was accepted: {payload}")

    # No row at all, or no groups although records match, is not a zero either.
    def empty(when):
        return lambda params, reply: {"features": []} if when(params) else reply
    for argv in (["fleet"], ["ruc"], ["licences"], ["pass-rates", "--test", "restricted"]):
        code, payload, _text, _server = invoke(*argv, server=Server(alter=empty(lambda p: "groupByFieldsForStatistics" not in p)))
        check(code == 6 and payload["results"] == [], f"{argv} accepted an empty reply: {payload}")
    for argv, column in ((["fleet", "--by", "fuel"], "MOTIVE_POWER"), (["ruc", "--by", "region"], "region"),
                         (["licences", "--by", "region"], "region"), (["pass-rates"], "testType")):
        code, payload, _text, _server = invoke(*argv, server=Server(alter=empty(lambda p: p.get("groupByFieldsForStatistics") == column)))
        check(code == 6 and "records match" in payload["error"]["message"], f"{argv} accepted missing groups: {payload}")

    # Real zeros stay zero: a count of 0, a SUM of 0, and the null SUM that SQL gives when nothing matches.
    nothing = ["ruc", "--year", "2026", "--fuel", "electric", "--type", "TRAILER/CARAVAN"]
    code, payload, _text, server = invoke(*nothing)
    check(code == 0 and payload["results"] == [{"km_purchased": 0, "licences_purchased": 0, "amount_purchased_nzd": 0}], payload)
    check(json.loads(server.queries[-1][1]["outStatistics"])[0]["statisticType"] == "count", "a null sum was not checked against a count")
    code, payload, _text, _server = invoke("ruc", server=Server(alter=change(lambda a: {k: 0 for k in a})))
    check(code == 0 and payload["results"][0]["km_purchased"] == 0, payload)
    code, payload, _text, _server = invoke("fleet", "--make", "nissan", "--council", "auckland", "--by", "model")
    check(code == 0 and payload["results"] == [] and payload["meta"]["total_vehicles"] == 0, payload)


def main() -> int:
    result = audit_skill(SKILL)
    if result["ok"]:
        check_no_individual_records()
        check_register()
        check_other_tables()
        check_failures()
        check_missing_totals()
        result["checks"].extend(("no_individual_records", "register", "other_tables", "failures", "missing_totals"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
