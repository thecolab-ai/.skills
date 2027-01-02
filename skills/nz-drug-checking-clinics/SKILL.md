---
name: nz-drug-checking-clinics
description: "Find dated drug checking clinics and festival sessions on The Level in New Zealand by region, with locations, access type and NZ local times. Excludes weekly schedules, test results and medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "NZ Drug Foundation"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://thelevel.org.nz/clinics/data"
  thecolab.allowed_domains: "thelevel.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Level dated clinics

Use the NZ Drug Foundation's [public calendar](https://thelevel.org.nz/drug-checking-clinics/filter)
to look up specifically dated sessions that have yet to end. Weekly
recurring hours and their closure exceptions are outside this lookup.
The site can refuse cloud connections. Try a home connection if blocked.

Run from this directory. The region name must match the calendar.
`--search` matches part of a clinic title or address. Both filters
ignore case, macrons and quote style. Omit filters for all verified dated sessions.

    python3 scripts/cli.py --json
    python3 scripts/cli.py --region Auckland --json
    python3 scripts/cli.py --events
    python3 scripts/cli.py --search "Wānaka" --json

- Include title, listed providers, region, address, access type, both dates and times
  with Pacific/Auckland offsets, calendar link and UTC retrieval time.
  Event clinics require an admission ticket. Multi-day spans give the
  outer dates and times only. Never infer continuous or current opening.
- Give returned and total verified sessions. Report partial coverage
  and name skipped entries even if filtering. Skips include duplicate
  listings and unverifiable provider links. A missed session or empty
  search cannot establish that no service exists. The update date is
  unknown. Check the calendar for changes and access conditions.
- No sample results, personal data, clinical guidance or bookings.

The [NZ Drug Foundation disclaimer](https://drugfoundation.org.nz/terms-and-policies/disclaimer-policy)
explains limits on the published information. Copyright NZ Drug Foundation.
No open licence or commercial reuse grant identified. MIT covers the code.
See [source notes](references/source-notes.md).
