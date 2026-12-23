#!/usr/bin/env python3
"""Drinking water safety, network leakage and wastewater consents, by supply and council."""
from __future__ import annotations

import io
import json
import re
import zipfile
import zlib
from datetime import date
from typing import Any

from support import ArgumentParser, SkillError, decode, fetch, fold, number, page, positive, read_csv, run

CKAN = "https://catalogue.data.govt.nz/api/3/action/package_search?fq=organization:the-water-services-authority&rows=100"
LANDING = "https://catalogue.data.govt.nz/dataset/"
HOSTS = ("catalogue.data.govt.nz",)
PUBLISHER = "Water Services Authority - Taumata Arowai"
LICENCE = "CC BY 4.0 (drinking water report); CC BY 3.0 NZ (network performance)"
SAFETY = re.compile(r"drinking-water-regulation-report-(20\d{2})")
NETWORK = re.compile(r"(?:network|national)-environmental-performance-report-(\d{2})-(\d{2})")
PRIVATE = "Private and Community"

ILI = "D-RE3 Infrastructure leakage index - ILI"
LOSS = "D-RE1 Total drinking water loss across network (m3/year)"
SUPPLIED = "D-EH4 Total volume of water supplied to network (m3/year)"
USE = "D-RE4 Median residential water consumption (L/connection/day)"
LOSS_TRUST = "D-RE1 to D-RE3 Data confidence"
USE_TRUST = "D-RE4 Data confidence"
NETWORK_COLUMNS = ("Org Name", "Supply ID", "Supply name", ILI, LOSS, "D-RE1 Reason not available", SUPPLIED,
                   "D-EH4 Reason not available", USE, "D-RE4 Reason not available", LOSS_TRUST, USE_TRUST)
CONSENT_COLUMNS = ("Org Name", "Network ID", "W-EH5 Type of resource consent", "W-EH6 Resource consent reference number",
                   "W-EH7 Resource consent expiry date", "W-EH7 Currently operating under this consent?", "W-EH8 Consent status",
                   "W-EH5 to W-EH8 Data confidence")
RULES = ("Source Water Monitoring", "Bacterial Treatment", "Protozoa Treatment", "Treatment for Small and Medium Supplies",
         "Treatment Chemical", "Distribution Zone Chemical Monitoring", "Distribution Microbiological Monitoring",
         "Distribution Safety Assurance", "Residual Disinfection")
SAFETY_NOTE = (
    "Counts are notices sent to the regulator during the year. They do not show whether the water is safe today; "
    "check the council or supplier for current notices."
)
NETWORK_NOTE = "Network figures are reported by the councils themselves; read the confidence rating, and treat extreme values or zeros with care."


def safety_columns(year: str) -> dict[str, str]:
    """Output name -> source column. Several source columns carry the year."""
    return {
        "unsafe_water_notices": "Supplier notifications received for maybe or is unsafe water",
        "supplier_limit_exceeded_notices": "Supplier notifications received for MAV exceedance",
        "lab_bacteria_exceedances": "Laboratory notifications received for bacterial MAV exceedance",
        "lab_chemical_exceedances": "Laboratory notifications received for chemical MAV exceedance",
        "arsenic": "Arsenic MAV exceeded",
        "lead": "Lead MAV exceeded",
        "nitrate": "Nitrate MAV exceeded",
        "temporary_advisories": f"Temporary consumer advisory active in {year}",
        "temporary_boil_water": "Temporary Consumer Advisory Category is Boil Water",
        "temporary_do_not_drink": "Temporary Consumer Advisory Category is Do Not Drink",
        "long_term_advisories": f"Long-term consumer advisory active in {year}",
        "long_term_boil_water": "Long-term Consumer Advisory Category is Boil Water",
        "long_term_do_not_drink": "Long-term Consumer Advisory Category is Do Not Drink",
        "long_term_advisories_at_year_end": f"Long-term consumer advisory active at end of {year}",
        "advisory_days": f"Days with active consumer advisory in {year}",
    }


class Report:
    """The newest year of one published dataset."""

    def __init__(self, catalogue: list[dict[str, Any]], pattern: re.Pattern[str], label: str) -> None:
        found = sorted((match.groups(), item) for item in catalogue if (match := pattern.fullmatch(item.get("name", ""))))
        if not found:
            raise SkillError(6, f"schema failure: no {label} in the data.govt.nz catalogue")
        self.year, self.item = found[-1]
        self.label = label
        files = [r for r in self.item.get("resources", []) if "csv" in f"{r.get('name')} {r.get('url')}".lower() and str(r.get("url", "")).endswith(".zip")]
        if len(files) != 1:
            raise SkillError(6, f"schema failure: expected one CSV zip in {self.item['name']}, found {len(files)}")
        self.url, self.published = files[0]["url"], str(files[0].get("last_modified") or "")[:10]
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(fetch(self.url, HOSTS)))
        except zipfile.BadZipFile as exc:
            raise SkillError(6, f"schema failure: {label} download is not a zip file") from exc

    def rows(self, ending: str, columns: tuple[str, ...]) -> list[dict[str, str]]:
        names = [name for name in self.zip.namelist() if name.endswith(ending)]
        if len(names) != 1:
            raise SkillError(6, f"schema failure: {self.label} has {len(names)} files ending {ending!r}, expected 1")
        try:
            body = self.zip.read(names[0])
        except (zipfile.BadZipFile, zlib.error) as exc:
            raise SkillError(6, f"schema failure: {self.label} zip is damaged") from exc
        rows = read_csv(decode(body, ending), ending, columns)
        # The published files are padded with blank rows.
        rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items() if isinstance(v, str) or v is None} for row in rows]
        rows = [row for row in rows if any(row.values())]
        if not rows:
            raise SkillError(6, f"schema failure: {ending} has only blank rows")
        return rows


def catalogue() -> list[dict[str, Any]]:
    try:
        payload = json.loads(decode(fetch(CKAN, HOSTS), "data.govt.nz catalogue"))
        result = payload["result"]
        if payload["success"] is not True or result["count"] > len(result["results"]):
            raise ValueError("incomplete catalogue answer")
        return result["results"]
    except (ValueError, KeyError, TypeError) as exc:
        raise SkillError(6, f"schema failure: data.govt.nz catalogue answer changed: {exc}") from exc


def figure(raw: str) -> float | int | None:
    if raw in ("", "NULL"):
        return None
    value = number(raw.replace(",", ""), "network figure")
    return int(value) if value == int(value) else value


def load_safety(items: list[dict[str, Any]]) -> tuple[Report, dict[str, dict[str, Any]]]:
    report = Report(items, SAFETY, "drinking water regulation report")
    year = report.year[0]
    counts = safety_columns(year)
    base = ("Supply ID", "Supply Name", "Supply Type", "Supplier Name", "Supplier category", "Supply Population", "Region",
            "Protozoa Barrier", "Bacterial Treatment", "Residual Disinfection", "DWSP Lodged")
    supplies = {}
    for row in report.rows("supply release data.csv", (*base, *counts.values())):
        supplies[row["Supply ID"].upper()] = {
            "supply_id": row["Supply ID"],
            "supply": row["Supply Name"],
            "supply_type": row["Supply Type"],
            "supplier": row["Supplier Name"],
            "supplier_category": row["Supplier category"],
            "region": row["Region"],
            "population": figure(row["Supply Population"]),
            "bacteria_treatment": row["Bacterial Treatment"],
            "protozoa_barrier": row["Protozoa Barrier"],
            "residual_disinfection": row["Residual Disinfection"],
            "safety_plan_lodged": row["DWSP Lodged"],
            **{key: int(number(row[column], column)) for key, column in counts.items()},
        }
    return report, supplies


def load_networks(items: list[dict[str, Any]]) -> tuple[Report, list[dict[str, Any]]]:
    report = Report(items, NETWORK, "network environmental performance report")
    rows = []
    for row in report.rows("DW_Network.csv", NETWORK_COLUMNS):
        item = {
            "supply_id": row["Supply ID"],
            "supply": row["Supply name"],
            "council": row["Org Name"],
            "leakage_index": figure(row[ILI]),
            "water_lost_m3": figure(row[LOSS]),
            "water_supplied_m3": figure(row[SUPPLIED]),
            "household_use_litres_per_day": figure(row[USE]),
            "leakage_confidence": row[LOSS_TRUST] or None,
            "use_confidence": row[USE_TRUST] or None,
        }
        reasons = {row[c] for c in ("D-RE1 Reason not available", "D-EH4 Reason not available", "D-RE4 Reason not available") if row[c]}
        if reasons:
            item["not_available_reason"] = "; ".join(sorted(reasons))
        rows.append(item)
    return report, one_per_network(rows)


def one_per_network(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A network drawing on two kinds of source has a row for each, both carrying the figures of the whole network."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        first = merged.setdefault((row["council"], row["supply_id"].upper(), fold(row["supply"])), row)
        differ = [name for name in row if name not in ("supply_id", "supply", "council", "not_available_reason", "conflicting_figures") and row[name] != first.get(name)]
        for name in differ:
            first[name] = None
        if differ:
            first["conflicting_figures"] = sorted({*first.get("conflicting_figures", []), *differ})
            said = [first.get("not_available_reason"), row.get("not_available_reason"), f"the report gives this network more than once, with different {', '.join(differ)}"]
            first["not_available_reason"] = "; ".join(dict.fromkeys(text for text in said if text))
    return list(merged.values())


def conflicts(networks: list[dict[str, Any]]) -> dict[str, Any]:
    """A warning naming the networks whose repeated rows disagree."""
    named = [f"{row['supply']} ({row['supply_id']}, {row['council']}): {', '.join(row['conflicting_figures'])}" for row in networks if row.get("conflicting_figures")]
    return {"warnings": [f"INCOMPLETE: the report gives different figures for the same network, so they are left out: {'; '.join(named)}."], "complete": False} if named else {}


def by_supply_id(networks: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {}
    for row in networks:
        if row["supply_id"]:
            found.setdefault(row["supply_id"].upper(), []).append(row)
    return found


def same_body(one: str, other: str) -> bool:
    """The two reports shorten some provider names: Watercare is also Watercare Services Ltd (Auckland)."""
    first, second = sorted((fold(one).rstrip("."), fold(other).rstrip(".")), key=len)
    return bool(first) and (second + " ").startswith(first + " ")


def own_network(supply: dict[str, Any], sharing: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """The supply's own network, then any others reported under its ID.

    The ID alone proves nothing, even when one network has it: the reports cover different suppliers, and some IDs are
    used twice. The supply's name or its supplier must agree as well.
    """
    named = [row for row in sharing if fold(row["supply"]) == fold(supply["supply"])]
    run_by = [row for row in named or sharing if same_body(row["council"], supply["supplier"])]
    own = named[0] if len(named) == 1 else run_by[0] if len(run_by) == 1 else None
    return own, [row for row in sharing if row is not own]


def not_joined(others: list[dict[str, Any]]) -> str:
    listed = "; ".join(f"{row['supply']}, run by {row['council']}" for row in others)
    return f"the network report uses this supply ID for {listed}, which could not be shown to be this supply"


def describe(*reports: Report) -> dict[str, Any]:
    periods, sources = [], []
    warnings = []
    for report in reports:
        if report.label.startswith("drinking"):
            period, end = f"calendar year {report.year[0]}", int(report.year[0])
        else:
            period, end = f"year to 30 June 20{report.year[1]}", 2000 + int(report.year[1])
        periods.append(f"{report.label}: {period}")
        sources.append({"dataset": LANDING + report.item["name"], "file": report.url, "published": report.published,
                        "licence": report.item.get("license_title")})
        if date.today().year - end > 2:
            warnings.append(f"The newest {report.label} covers the {period}.")
    extra: dict[str, Any] = {"source_url": LANDING + reports[0].item["name"], "latest_data": "; ".join(periods), "sources": sources}
    if warnings:
        extra["stale_warning"] = " ".join(warnings)
    return extra


def cmd_supply(args):
    query = fold(args.name)
    if not query:
        raise SkillError(2, "give a supply name or ID")
    items = catalogue()
    safety, supplies = load_safety(items)
    if args.name.strip().upper() in supplies:
        chosen = [supplies[args.name.strip().upper()]]
    else:
        exact = [s for s in supplies.values() if fold(s["supply"]) == query]
        chosen = exact or [s for s in supplies.values() if query in fold(s["supply"])]
    if args.region:
        regions = {fold(s["region"]) for s in supplies.values()}
        if fold(args.region) not in regions:
            raise SkillError(2, f"unknown region {args.region!r}. Choose from: {'; '.join(sorted({s['region'] for s in supplies.values()}))}")
        chosen = [s for s in chosen if fold(s["region"]) == fold(args.region)]
    if not chosen:
        raise SkillError(2, f"no registered supply matches {args.name!r}. Supplies are often named after a scheme, not the town; try council NAME")
    network, networks = load_networks(items)
    by_id = by_supply_id(networks)
    rule_columns = tuple(f"{name} Performance" for name in RULES)
    results = {row["Supply ID"].upper(): row for row in safety.rows("DWQAR release data.csv", ("Supply ID", *rule_columns))}
    chosen.sort(key=lambda s: -(s["population"] or 0))
    shown, counts = page(chosen, args.limit)
    rows = []
    for supply in shown:
        key = supply["supply_id"].upper()
        own, others = own_network(supply, by_id.get(key, []))
        joined = {k: v for k, v in own.items() if k not in ("supply_id", "supply", "council")} if own else None
        rules = {fold(name).replace(" ", "_"): results[key][column] for name, column in zip(RULES, rule_columns)} if key in results else None
        rows.append({**supply, "rule_results": rules, "network": joined, **({"other_networks_with_this_id": others} if others else {}),
                     **({"network_note": not_joined(others)} if others and not own else {})})
    extra = describe(safety, network)
    extra["note"] = SAFETY_NOTE + " rule_results are published for council and government supplies only."
    ids = {supply["supply_id"].upper() for supply in shown}
    return rows, {**extra, **counts, **conflicts([net for net in networks if net["supply_id"].upper() in ids])}, (
        "supply_id", "supply", "supplier", "region", "population", "unsafe_water_notices", "lab_bacteria_exceedances", "lab_chemical_exceedances",
        "temporary_advisories", "long_term_advisories_at_year_end", "advisory_days", "network_note")


def pick_council(query: str, names: set[str]) -> str:
    wanted = fold(query)
    for test in (lambda n: fold(n) == wanted, lambda n: fold(n).startswith(wanted + " "), lambda n: bool(wanted) and wanted in fold(n)):
        hits = sorted(name for name in names if test(name))
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise SkillError(2, f"{query!r} matches more than one: {'; '.join(hits)}")
    raise SkillError(2, f"no council or provider matches {query!r}. Choose from: {'; '.join(sorted(names))}")


def cmd_council(args):
    items = catalogue()
    safety, supplies = load_safety(items)
    network, networks = load_networks(items)
    public = [s for s in supplies.values() if s["supplier_category"] != PRIVATE]
    name = pick_council(args.name, {s["supplier"] for s in public} | {n["council"] for n in networks})
    by_id = by_supply_id(networks)
    # The two reports name some providers differently (Watercare), so also join on the supply ID.
    # An ID can also be shared with another council's network, so the supply's own network must be this council's.
    def runs(supply: dict[str, Any]) -> bool:
        own, _ = own_network(supply, by_id.get(supply["supply_id"].upper(), []))
        return supply["supplier"] == name or bool(own and own["council"] == name)

    chosen = [s for s in public if runs(s)]
    listed = {s["supply_id"].upper() for s in chosen}
    rows = []
    for supply in sorted(chosen, key=lambda s: -(s["population"] or 0)):
        own, others = own_network(supply, by_id.get(supply["supply_id"].upper(), []))
        net = own or {}
        rows.append({"provider": name, **supply, "leakage_index": net.get("leakage_index"), "water_lost_m3": net.get("water_lost_m3"),
                     "household_use_litres_per_day": net.get("household_use_litres_per_day"), "leakage_confidence": net.get("leakage_confidence"),
                     "not_available_reason": not_joined(others) if others and not own else net.get("not_available_reason")})
        rows += [{"provider": name, **other, "safety_data": f"reported under the same supply ID as {supply['supply']}, whose row has the drinking water figures"}
                 for other in others if other["council"] in (name, net.get("council"))]
    # A few networks use an ID that is not in the safety report, or is another provider's there.
    for net in networks:
        key = net["supply_id"].upper()
        if net["council"] == name and key not in listed:
            theirs = f"in the drinking water report this supply ID is {supplies[key]['supply']}, run by {supplies[key]['supplier']}" if key in supplies else "this supply ID is not in the drinking water report"
            rows.append({"provider": name, **net, "safety_data": theirs})
    shown, counts = page(rows, args.limit)
    ids = {row["supply_id"].upper() for row in shown}
    counts.update(conflicts([net for net in networks if net["supply_id"].upper() in ids and net["council"] in {name, *(row.get("council") for row in shown)}]))
    extra = describe(safety, network)
    extra["note"] = f"{SAFETY_NOTE} {NETWORK_NOTE}"
    return shown, {**extra, **counts}, ("supply_id", "supply", "population", "unsafe_water_notices", "lab_bacteria_exceedances",
                                       "advisory_days", "leakage_index", "water_lost_m3", "household_use_litres_per_day", "leakage_confidence",
                                       "not_available_reason", "safety_data")


NETWORK_METRICS = {"leakage": "leakage_index", "water-loss": "water_lost_m3", "consumption": "household_use_litres_per_day"}
SAFETY_METRICS = {"advisory-days": "advisory_days", "unsafe-notices": "unsafe_water_notices"}
UNITS = {
    "leakage": "infrastructure leakage index: real losses divided by the lowest loss technically achievable",
    "water-loss": "cubic metres a year",
    "consumption": "litres per household connection per day (median)",
    "advisory-days": "days in the year with at least one advisory",
    "unsafe-notices": "supplier notices in the year that water was or may be unsafe",
}


def cmd_rank(args):
    if args.by == "council" and args.metric != "water-loss":
        raise SkillError(2, "--by council works with --metric water-loss only; the other measures cannot be added up")
    items = catalogue()
    if args.metric in SAFETY_METRICS:
        report, supplies = load_safety(items)
        pool = [s for s in supplies.values() if s["supplier_category"] != PRIVATE and s["supply_type"] == "Networked supply"]
        field, owner, trust = SAFETY_METRICS[args.metric], "supplier", None
        extra = describe(report)
        extra["note"] = f"{SAFETY_NOTE} Council and government networked supplies only."
    else:
        report, pool = load_networks(items)
        field, owner = NETWORK_METRICS[args.metric], "council"
        trust = "use_confidence" if args.metric == "consumption" else "leakage_confidence"
        extra = describe(report)
        extra["note"] = NETWORK_NOTE
    reported = [row for row in pool if row[field] is not None]
    if not reported:
        raise SkillError(6, f"schema failure: no values for {args.metric}")
    if args.by == "council":
        groups: dict[str, list[dict[str, Any]]] = {}
        for row in pool:
            groups.setdefault(row["council"], []).append(row)
        rows = []
        for name, members in groups.items():
            known = [m[field] for m in members if m[field] is not None]
            whole, total = len(known) == len(members), round(sum(known)) if known else None
            if known:
                rows.append({"council": name, "value": total if whole else None, "partial_value": None if whole else total,
                             "networks_reported": len(known), "networks_not_reported": len(members) - len(known)})
        partial = sorted((r for r in rows if r["value"] is None), key=lambda r: -r["partial_value"])
        if partial:
            largest = "; ".join(f"{r['council']} ({r['partial_value']:,})" for r in partial[:3])
            extra["not_ranked"] = (f"{len(partial)} councils left out some networks. Their partial_value is only a part, so they are listed after the ranked councils "
                                   f"and could belong anywhere above that figure. Largest parts: {largest}")
        if len(groups) > len(rows):
            extra["councils_with_no_figure"] = len(groups) - len(rows)
        columns = ("council", "value", "partial_value", "networks_reported", "networks_not_reported")
    else:
        rows = [{"supply_id": r["supply_id"], "supply": r["supply"], "council": r[owner], "value": r[field], "confidence": r[trust] if trust else None}
                for r in reported]
        columns = ("supply_id", "supply", "council", "value", "confidence")
    def place(row: dict[str, Any]) -> tuple[bool, float, str]:
        number = row["partial_value"] if row["value"] is None else row["value"]
        return row["value"] is None, number if args.lowest else -number, row["council"]

    rows.sort(key=place)
    shown, counts = page(rows, args.limit)
    extra.update(metric=args.metric, units=UNITS[args.metric], not_reported=len(pool) - len(reported))
    counts["complete"] = counts["complete"] and not extra["not_reported"]
    if args.metric in NETWORK_METRICS:
        counts.update(conflicts([row for row in pool if {field, trust if args.by == "supply" else field} & set(row.get("conflicting_figures", []))]))
    return shown, {**extra, **counts}, columns


STATUSES = {"expired": "expired", "s124": "operating under s124 rma", "active": "active"}


def cmd_wastewater(args):
    items = catalogue()
    report = Report(items, NETWORK, "network environmental performance report")
    # Two councils can use one ID (WWN-00228 is a Riversdale in Southland and another in Masterton), so a plant needs its council too.
    plants: dict[str, list[tuple[str, str]]] = {}
    for row in report.rows("WW_Network.csv", ("Org Name", "Wastewater network ID", "Wastewater network/plant name")):
        if row["Wastewater network ID"]:
            plants.setdefault(row["Wastewater network ID"].upper(), []).append((row["Org Name"], row["Wastewater network/plant name"]))
    raw = report.rows("WW_Consent.csv", CONSENT_COLUMNS)
    name = pick_council(args.council, {row["Org Name"] for row in raw}) if args.council else None
    if STATUSES["active"] not in {fold(row["W-EH8 Consent status"]) for row in raw}:
        raise SkillError(6, "schema failure: wastewater consent status values changed")
    rows, blank = [], 0
    for row in raw:
        if name and row["Org Name"] != name:
            continue
        status = fold(row["W-EH8 Consent status"])
        if status not in STATUSES.values():
            blank += 1
            if args.status:
                continue
        elif args.status and status != STATUSES[args.status]:
            continue
        expiry = row["W-EH7 Resource consent expiry date"]
        dated = re.match(r"\d{4}-\d{2}-\d{2}", expiry)
        listed = plants.get(row["Network ID"].upper(), [])
        own = {plant for council, plant in listed if fold(council) == fold(row["Org Name"]) and plant}
        elsewhere = "; ".join(sorted({f"{plant or 'an unnamed plant'}, run by {council}" for council, plant in listed})) if listed and len(own) != 1 else None
        rows.append({
            "council": row["Org Name"],
            "network_id": row["Network ID"],
            "plant": next(iter(own)) if len(own) == 1 else None,
            **({"plant_note": f"the report's network list has this ID as {elsewhere}, so the plant for this consent is not known"} if elsewhere else {}),
            "consent_type": row["W-EH5 Type of resource consent"] or None,
            "consent_reference": row["W-EH6 Resource consent reference number"] or None,
            "expiry_date": dated.group(0) if dated else None,
            "expiry_text": None if dated or not expiry else expiry,
            "in_use": row["W-EH7 Currently operating under this consent?"] or None,
            "status": row["W-EH8 Consent status"] or "not stated",
            "confidence": row["W-EH5 to W-EH8 Data confidence"] or None,
        })
    rows.sort(key=lambda r: (r["council"], r["expiry_date"] or "9999", r["network_id"]))
    shown, counts = page(rows, args.limit)
    extra = describe(report)
    extra["note"] = (
        "Status is as each council reported it. 'Operating under s124 RMA' means the old consent has run out but its terms still apply "
        "while a new application is decided. An expired consent may belong to work that has ended: check in_use."
    )
    if not rows:
        extra["empty_note"] = f"No {args.status or ''} wastewater consents were reported{' by ' + name if name else ''} for this year."
    extra["status_not_stated"] = blank
    return shown, {**extra, **counts}, ("council", "network_id", "plant", "consent_type", "consent_reference", "expiry_date", "in_use", "status", "plant_note")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="NZ drinking water safety, leakage and wastewater consents, yearly")
    sub = parser.add_subparsers(dest="command", required=True)
    item = sub.add_parser("supply", help="one town's drinking water: notices, advisories, treatment, rule results and leakage")
    item.add_argument("name", help="supply name or ID, e.g. Queenstown or QUE001")
    item.add_argument("--region", help="narrow a common name, e.g. Otago")
    item.add_argument("--limit", type=positive, default=10)
    item.set_defaults(func=cmd_supply)
    item = sub.add_parser("council", help="every supply a council or provider runs, with safety and leakage figures")
    item.add_argument("name", help="e.g. 'Southland District' or Watercare")
    item.add_argument("--limit", type=positive, default=60)
    item.set_defaults(func=cmd_council)
    item = sub.add_parser("rank", help="highest or lowest supplies on one measure")
    item.add_argument("--metric", choices=[*NETWORK_METRICS, *SAFETY_METRICS], required=True)
    item.add_argument("--by", choices=("supply", "council"), default="supply", help="council adds up water-loss across its networks")
    item.add_argument("--lowest", action="store_true", help="lowest first")
    item.add_argument("--limit", type=positive, default=15)
    item.set_defaults(func=cmd_rank)
    item = sub.add_parser("wastewater", help="wastewater resource consents and whether they have expired")
    item.add_argument("--council", help="council or provider name")
    item.add_argument("--status", choices=STATUSES, help="s124 means running on old terms while a new consent is decided")
    item.add_argument("--limit", type=positive, default=50)
    item.set_defaults(func=cmd_wastewater)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run("nz-water-performance", build_parser(), argv, LANDING, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
