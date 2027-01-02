---
name: auckland-parking-leases
description: "Look up Auckland Transport monthly parking lease prices in New Zealand by car park, suburb or area, including reserved and allocated spaces, lease hours, clearance and closure notices. No live vacancies, casual rates, applications or price calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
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
  thecolab.source_url: "https://at.govt.nz/driving-and-parking/monthly-parking-leases/lease-car-park-locations"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Parking Leases

Use from this folder for personal enquiries about
[monthly leases](https://at.govt.nz/driving-and-parking/monthly-parking-leases/lease-car-park-locations).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py "Victoria Street"
python3 scripts/cli.py Manukau --json
python3 scripts/cli.py "Greys Avenue" --json
python3 scripts/cli.py "micro" --json
```

Omit the search term for the full single-page listing. A term matches
the index label, area, description, notices, monthly options or details
including hours and access. Matching ignores case, macrons, quote styles
and dash variants. Option searches start at a word boundary so `allocated`
excludes `unallocated`. A match returns the whole site. Check which option
or street matched. Unknown terms on a complete listing give exit 2.

- Report the monthly option text in NZD, including allocation, vehicle and
  level restrictions. Keep leaseholder hours separate from general opening
  hours. Times are Pacific/Auckland and clearances are in metres.
- Include notices and access details. A null price means unknown. A closure
  may have exceptions. Space counts describe the site. Vacancies are unknown.
  No applications, bonds, live availability, casual prices or cost estimates.
- Give AT's page update date (`meta.latest_data`), UTC retrieval time and
  source. `total` counts matches and `listed` counts sites. The page says
  Auckland Council now manages this service. See [source notes](references/source-notes.md).

If `meta.paging_complete` is false, report `skipped_count` and the names in
`skipped`. Listed counts include skipped records. An incomplete listing
with no verified matches exits 6.

A verified empty listing exits 0. No lease car parks listed. Space availability unknown.

## Use and attribution

The [AT terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit access to personal and domestic service enquiries and authorised business
with AT. Under the [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement)
a single copy is permitted for personal, non-commercial use. Acknowledge
© Auckland Transport, reproduce accurately and avoid misleading or derogatory use.
Marks require permission. MIT covers the code.
