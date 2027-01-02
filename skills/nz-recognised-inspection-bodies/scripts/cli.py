#!/usr/bin/env python3
"""WorkSafe's register of recognised inspection bodies for cranes, pressure equipment, pipelines and more.

Every answer carries source_url, publisher, licence and retrieved_at, added in worksafe.py.
"""
from __future__ import annotations

from typing import Any

import worksafe as ws

PATH = "/tools-registers-resources/registers/recognised-inspection-bodies/"
NOTE = ("Equipment and services are two separate lists as WorkSafe publishes them. The register does not say that a body offers "
        "every listed service for every listed type of equipment, so confirm the exact combination with the body. "
        "Contact people, phone and email are on the register page.")


def body(article: ws.empty_page.Node) -> dict[str, Any]:
    rows = ws.labelled(article)
    head = ws.one(ws.under(article, lambda n: n.tag == "h3"), "name")
    name = ws.text(head).replace("\n", " ")

    def value(label: str) -> str | None:
        if label == "Website" and label not in rows:
            return None
        found = ws.text(rows[label])
        return None if found in ("", "Not provided") else found

    equipment, services = value("Equipment"), value("Services")
    address = [line.strip(" ,") for line in (value("Address") or "").split("\n")]
    if not name or not equipment or not services:
        raise ValueError("no name, equipment or services")
    return {"id": head.get("id") or name, "organisation": name,
            "equipment": [part.strip() for part in equipment.split(",")],
            "services": [part.strip() for part in services.split(",")],
            "country": value("Country"), "address": ", ".join(filter(None, address)) or None,
            "website": value("Website")}


def bodies(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    register = ws.Register(PATH, "article.register-wrapper", body).read()
    equipment = register.choice("EquipmentType", args.equipment)
    service, country = register.choice("Service", args.service), register.choice("Country", args.country)
    rows = [r for r in register.rows
            if equipment in (None, *r["equipment"]) and service in (None, *r["services"]) and country in (None, r["country"])
            and ws.hits(asked, r["organisation"], r["address"]) == len(asked)]
    rows.sort(key=lambda r: (r["country"] != "New Zealand", ws.plain(r["country"] or "zz"), ws.plain(r["organisation"])))
    meta = ws.base_meta(ws.BASE + PATH)
    shown = ws.limited(rows, args.limit, meta)
    meta.update(register.meta(), register_date=None,
                register_date_note="WorkSafe gives no update date for this register. It was read live at the retrieval time.",
                note=NOTE)
    if not rows:
        meta["no_match_note"] = "No listed body fits all of these. Try fewer filters or another spelling of the name."
    return [{k: v for k, v in r.items() if k != "id"} for r in shown], meta


def build() -> ws.Parser:
    parser = ws.Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("list", help="recognised bodies by equipment, service, country, name or address")
    command.add_argument("text", nargs="*", help="words that must all be in the organisation's name or address")
    command.add_argument("--equipment", help="Pressure equipment, Cranes, Passenger ropeways, Petroleum exploration & extraction, or Pipelines")
    command.add_argument("--service", help="Design verification, Fabrication, or In-service inspections")
    command.add_argument("--country", help="for example 'New Zealand' (default: all, New Zealand first)")
    command.add_argument("--limit", type=ws.count, default=20, help="entries to show, 0 for all (default 20)")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    command.set_defaults(run=bodies)
    return parser


def main(argv: list[str] | None = None) -> int:
    return ws.main(build(), argv, ws.BASE + PATH)


if __name__ == "__main__":
    raise SystemExit(main())
