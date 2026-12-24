---
name: act-liquor-licences
description: "Look up ACT liquor licences for venues in Canberra, Australia by trading name, number or listed suburb. Returns licence types and published issue and expiry dates, including past dates. Excludes trading hours, licensee details and current validity."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "business"
  thecolab.source_owner: "ACT Government, City and Environment"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/i6ry-8hhd"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT liquor licences

Read the ACT Government's daily [liquor licence list](https://www.data.act.gov.au/Business-and-Industry/Liquor-Licences/i6ry-8hhd).

```bash
python3 skills/act-liquor-licences/scripts/cli.py --licence 13009254
python3 skills/act-liquor-licences/scripts/cli.py --name "Hyatt Hotel" --json
python3 skills/act-liquor-licences/scripts/cli.py --suburb Braddon --json
```

Choose one filter. Trading name fragments and exact suburbs ignore case and repeated spaces. Licence numbers take eight or eleven digits. Include every matching entry. A number can have multiple rows with different locality details. Omitted suburb, state and postcode fields are unknown. A suburb filter misses entries with an absent or different locality.

- Report the trading name, number, licence type and code, locality as printed, issue and expiry dates and any past date warning. Dates follow Canberra local time (Australia/Sydney). `past_expiry_date` only compares the listed expiry with the retrieval day. The list retains elapsed dates and does not establish current validity, renewal, venue operation, trading hours or permission to serve alcohol.
- Give matched rows, distinct matching numbers, total rows, missing suburb count for the whole register, source link, latest portal row update and retrieval time (both UTC). JSON metadata includes `paging_complete`. This skill omits licensees, street addresses and licence conditions.
- Invalid input, or no match in a populated register, exits 2. A verified empty register exits 0 with no results and current authority unknown. Missing zone data exits 3, blocked or unavailable source 4 or 5, inconsistent or incomplete data 6. See [source notes](references/source-notes.md).

Credit ACT Government, City and Environment, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data are filtered and dates reformatted. The past date marker is added locally.

The ACT data portal’s robots.txt asks for one second between requests.
