---
name: darwin-parking-fees
description: "Check Darwin, Australia CBD on-street zone prices and off-street car park rates, paid periods, time and height limits, early bird and overnight notes. Excludes permits, promotions, totals and live parking availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.place: "darwin"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Darwin"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.darwin.nt.gov.au/resident-services/parking"
  thecolab.allowed_domains: "www.darwin.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Darwin city parking fees

Read the City of Darwin's [on-street zones](https://www.darwin.nt.gov.au/resident-services/parking/on-street-parking-fees)
or [off-street car parks](https://www.darwin.nt.gov.au/resident-services/parking/off-street-parking-fees).
Run from this skill folder.

```bash
python3 scripts/cli.py on-street --name "Zone A"
python3 scripts/cli.py off-street --name "West Lane" --json
```

Omit `--name` for the whole selected table. It matches case-insensitive
substrings. Report AUD, Darwin local time (ACST, UTC+9:30 year-round),
the source URL and UTC retrieval. Neither table states an effective date.
Report matches out of the total and name and count any skipped entries
when `meta.partial` is true.

- **On street** — include the fee bands, paid periods, maximum stay,
  ticket validity and the 1/4P exception. The table omits public holiday
  variations and temporary offers.
- **Off street** — distinguish paid periods from opening hours. Null means
  unknown. Preserve early bird limits, fees for vehicle release, height
  restrictions and all `meta.conditions`. The general free-after-hours
  statement overlaps with the garages' overnight rates. Keep both and
  leave the exact overnight window unknown.
  If `meta.count_mismatch`, report the advertised and table counts for
  all parks and for multi-storey garages. Unlisted prices are unknown.
- These are standard listings. No price calculation, live availability,
  permit lookup, parking decision or payment.

Credit City of Darwin. No open licence or commercial reuse grant was found
on the [parking pages](https://www.darwin.nt.gov.au/resident-services/parking).
Check rights before republication. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
JSON uses `scripts/provenance.py`.

The site’s robots.txt excludes /search/ and permits the public pages read here.
