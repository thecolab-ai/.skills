---
name: brisbane-pet-fees
description: "Check Brisbane City Council pet fees in Queensland, Australia. Returns dog registration and renewal prices, concessions, and animal rehoming centre release and microchipping charges for dogs and cats. No quotes, eligibility decisions or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://www.brisbane.qld.gov.au/animals-and-pets/animal-registration-and-permits/register-your-pet"
  thecolab.allowed_domains: "www.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane pet fees

Use for Brisbane City Council, Queensland, Australia. Read the council's published charges for registering a dog or collecting an impounded cat or dog. No payments, totals, legal advice, release decisions or regulated dog registration schedule.

```bash
python3 scripts/cli.py registration
python3 scripts/cli.py impound --json
```

Both commands accept `--json`. Keep `meta.conditions`, table and group names and any row note with the price. Registration includes first-year fees, annual renewals and association rates. The fees page describes pension discounts and exemptions separately. The adoption rate depends on an approved facility. Council lists a release fee for seized or declared dangerous dogs while its collection conditions exclude declared dangerous or menacing animals. Do not infer eligibility.

The registration conditions also include published renewal timing, tag replacement, refund terms and the cat registration exception when available. Keep the refund deadlines together and distinguish the cat permit threshold from registration.

Amounts are AUD decimal strings. Each invocation reads one entire page without caching. `modified_utc` is the council's edit time for the table component. `latest_data` is the latest edit among returned rows. The pages give no explicit effective dates. Brisbane uses AEST (UTC+10) year-round.

`meta.total` counts returned and skipped entries, including expected fees that disappeared. Report partial answers and name the skipped fees. Exit 2 indicates invalid arguments, 4 blocked or rate limited, 5 fetch failure and 6 changed or unverifiable data, including a future table timestamp. Report any warnings for tables over 366 days old.

Sources are Council's [registration page](https://www.brisbane.qld.gov.au/animals-and-pets/animal-registration-and-permits/register-your-pet) and [impound page](https://www.brisbane.qld.gov.au/animals-and-pets/lost-and-found-animals/impounded-animals). © Brisbane City Council 2016. Selected and reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Council terms](https://www.brisbane.qld.gov.au/about-council/governance-and-strategy/privacy-and-legal) exclude branding, trade marks, third-party and separately marked material.

See [source notes](references/source-notes.md) for parsing and fixture details.
