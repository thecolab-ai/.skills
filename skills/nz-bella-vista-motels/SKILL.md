---
name: nz-bella-vista-motels
description: "Find Bella Vista motels in New Zealand and read the address, weekday and weekend office hours, check-in and check-out, advertised features and room headings including bedding and guest labels. No guaranteed capacity, rates, vacancies or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Bella Vista"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.bellavista.co.nz/our-motels"
  thecolab.allowed_domains: "www.bellavista.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bella Vista motels

Run in this skill directory. No sign-in required.

```bash
python3 scripts/cli.py list --json
python3 scripts/cli.py get Wānaka
python3 scripts/cli.py get "Fox Glacier" --json
```

Use a listed destination or slug. Matching ignores case and macrons.
The directory covers Bella Vista only. A detail result counts advertised
room options, not units in stock. Hours are local to Pacific/Auckland.
Special holiday hours and the page update date are unknown. Cite the
property URL and UTC retrieval time.

`meta.features` quotes the property's advertised features, such as parking
or EV charging. A missing mention or null list leaves that feature unknown.
Treat conditions in the text as publisher statements. Availability is unknown.

Room options can include conference rooms. A null `bed_label` means the
heading lists no bedding. If `meta.partial` is true, report the skipped
entries in `meta.skipped`, `skipped_count` and `returned` out of `total`.
For `get`, directory issues are separate in `directory_skipped` and
`directory_skipped_count`.
If the room section is blank, the command exits 6 and keeps the
verified address and hours in the error metadata. Room count is unknown.

Keep `room_warning` with the raw guest and bed labels. Room headings
can conflict with detailed descriptions, including a suspect 20-person
label at Fox Glacier and a bed count at Hamilton. Do not infer sleeping
capacity, suitable occupancy, available beds or rates from these fields.

[Bella Vista terms](https://www.bellavista.co.nz/about/terms-and-conditions)
say the booking confirmation gives access times. Early arrival and late
checkout are discretionary and may cost extra. Extra guests need permission
and can incur a charge. Copyright Bella Vista. No open licence or commercial
reuse permission found. MIT applies to the code.
See [source notes](references/source-notes.md).
