#!/usr/bin/env python3
"""People seen, contacts and bed nights of specialist mental health and addiction services in New Zealand."""
from __future__ import annotations

import sys

import figurenz
from figurenz import Dim, Table

PUBLISHER = "Health New Zealand | Te Whatu Ora, republished by Figure.NZ"
SERVICES = "by mental health and addiction services"
PEOPLE, FACE = f"Number of clients seen {SERVICES}", f"Number of clients seen face to face {SERVICES}"
CONTACTS, FACE_CONTACTS = f"Number of contacts {SERVICES}", f"Number of face to face contacts {SERVICES}"
NIGHTS = "Number of bed nights at mental health and addiction services"

TABLES = {
    "teams": Table(
        search="mental health",
        title=r"Mental Health - People seen by mental health and addiction services by service provider and team type \d{4}\D\d{4}",
        slug="fjhmwpPZFx1fkAp5",
        provider="Te Whatu Ora - Health New Zealand",
        year="Year ended June",
        period=lambda year: f"year ended 30 June {year}",
        ends=(6, 30, 0),
        due=26,
        min_rows=2000,
        dims=[Dim("team", "Team type", default="Total", loose=True, help="team type, such as inpatient, community or eating disorder",
                  aliases={"drug and alcohol": "Alcohol and Drug Team", "addiction": "Alcohol and Drug Team", "AOD": "Alcohol and Drug Team",
                           "all teams": "Total", "residential": "Residential / Accommodation Team", "NASC": "Needs Assessment and Service Coordination Team"}),
              Dim("provider", "Service provider", default="Total", loose=True, help="dhb (district services) or ngo",
                  aliases={"dhb": "District health board", "district": "District health board", "districts": "District health board",
                           "hospital": "District health board", "ngo": "Non-governmental organisation"}),
              Dim("measure", "Measure", help="people, people face to face, contacts, contacts face to face, or bed nights",
                  aliases={"people": PEOPLE, "clients": PEOPLE, "people seen": PEOPLE, "people face to face": FACE, "clients face to face": FACE,
                           "contacts": CONTACTS, "contacts face to face": FACE_CONTACTS, "face to face contacts": FACE_CONTACTS,
                           "bed nights": NIGHTS, "beds": NIGHTS, "nights": NIGHTS})],
        notes=["Specialist services only. Care from a GP or practice nurse is not counted, and nor are people who got no service.",
               "One person can be seen by several teams, so people by team add up to more than the total. Someone seen in two years counts in both.",
               "A contact can be by phone. Bed nights are nights used in the year, not beds available now."],
    ),
}


def main(argv: list[str] | None = None) -> int:
    return figurenz.main(sys.argv[1:] if argv is None else argv, tables=TABLES, publisher=PUBLISHER,
                         about="Yearly activity of New Zealand's specialist mental health and addiction services, by team type.")


if __name__ == "__main__":
    raise SystemExit(main())
