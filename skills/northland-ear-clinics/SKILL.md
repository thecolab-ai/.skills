---
name: northland-ear-clinics
description: "Look up Northland, New Zealand mobile ear clinics for children and young people by town or area. Read Health NZ locations, printed date and time lines, booking or drop-in rules and unconfirmed dates. No inferred year, current opening, hearing tests or appointments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.healthnz.govt.nz/hospitals-services/hospitals/northland/community-clinics/mobile-ear-clinic"
  thecolab.allowed_domains: "www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland mobile ear clinic listings

Use [Health NZ's mobile ear clinic schedule](https://www.healthnz.govt.nz/hospitals-services/hospitals/northland/community-clinics/mobile-ear-clinic)
for published locations and access arrangements. Run from this directory.
Search on any part of an area, clinic or address, ignoring case and macrons.
Use `--find drop-in` or `--find appointments` for the published access type.
These include clinics with pending dates.

    python3 scripts/cli.py --json
    python3 scripts/cli.py --find Kaikohe
    python3 scripts/cli.py --find Onerahi --json

- Keep each location, drop-in or appointment note, date lines and separate
  time heading together. Per-date times can differ from the heading.
  A date range is one printed line. Times are local to Northland.
- **Never infer a year or next visit.** Some dates have no year and
  weekdays may conflict with dates. Keep pending dates unconfirmed.
  Include the published contact for checking visits. Appointment
  availability and current opening are unknown.
- Keep the service list and its age range in `meta.notes` together with
  the introduction. The service excludes hearing tests. School visits may be communicated
  separately. No clinical advice, age assessment or booking.
- Report source URL, page update (`latest_data`), age in New Zealand
  calendar days and UTC retrieval time. Counts refer to listings on one
  page. Report the skipped clinics when partial. A missing match does
  not establish that a town lacks a service.

Health NZ's [robots.txt](https://www.healthnz.govt.nz/robots.txt)
disallows automated access to this path for general crawlers. Check
that your use is allowed. Some connections can receive HTTP 403.

Credit Health New Zealand | Te Whatu Ora. Its
[copyright terms](https://www.healthnz.govt.nz/copyright) license text
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with
exceptions including photographs, illustrations, logos and third-party
material. Include the licence and note that listings have been selected
and reformatted. No endorsement implied. See [source notes](references/source-notes.md).
