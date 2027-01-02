---
name: act-parking-fees
description: "Read ACT Government parking fees in Canberra, Australia. Look up pay and display maximum charges, hourly rates, area restrictions and prepaid weekly or monthly ticket prices. No individual cost calculation, space availability or private car parks."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data for Australia/Sydney and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra © Australian Capital Territory"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/parking-fees"
  thecolab.allowed_domains: "www.accesscanberra.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT Government parking fee tables

Run once from the skill folder to read [Access Canberra parking fees](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/parking-fees).

```bash
python3 scripts/cli.py all --json
```

Omit `--json` for text. For a single table replace `all` with `short` (all areas with short-stay pay parking), `city` (City Centre), `town` (Belconnen, Woden and Tuggeranong), `yarralumla`, `group` (Dickson, Kingston and Manuka) or `prepaid` (weekly and monthly tickets).

**Keep both the section and the exact restriction.** Several rows apply only to named suburbs, a single street or selected locations. The short-stay and area tables overlap. Quote both when relevant. Give the maximum and hourly rate separately in AUD. A blank hourly rate is unknown. Use the published signage caveat and prepaid conditions in metadata. No stay calculations, advice on which rate applies or availability guarantees.

Report the schedule effective date (Canberra local time), UTC retrieval time, source link and any skipped rows. The 2021 date in the prepaid note describes introduction of the tickets. See [source notes](references/source-notes.md).

Allow at least 20 seconds between requests per [robots.txt](https://www.accesscanberra.act.gov.au/robots.txt). The site can intermittently return 403. No rate is verified on failure.

Credit Access Canberra, © Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Copyright and disclaimer](https://www.accesscanberra.act.gov.au/copyright-and-disclaimer) excludes third-party material, some branding and separately licensed content. Tables selected and formatting simplified.
