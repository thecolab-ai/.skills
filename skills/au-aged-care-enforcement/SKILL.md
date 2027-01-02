---
name: au-aged-care-enforcement
description: "Look up Australian aged care provider registration status, suspension, revocation and regulatory notices by entity, business name or ABN in the Commission’s Provider Register. Excludes individual workers, facility ratings and full compliance histories."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Aged Care Quality and Safety Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.agedcarequality.gov.au/media/102211"
  thecolab.allowed_domains: "www.agedcarequality.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian aged care provider registration and notices

Query the [Aged Care Quality and Safety Commission Provider Register](https://www.agedcarequality.gov.au/media/102211)
with Python 3.10+ and network access. Run from the repository root.

```bash
python3 skills/au-aged-care-enforcement/scripts/cli.py "Australian Unity Retirement Living Management"
python3 skills/au-aged-care-enforcement/scripts/cli.py 24000770598 --json
python3 skills/au-aged-care-enforcement/scripts/cli.py --notices --json
```

Search entity or business name by case-insensitive substring, or give all
11 digits of an ABN. Spaces, dashes and an ABN prefix are accepted, for example
`"ABN 24 000 770 598"`. Name matching ignores full stops and accents.
Spaced digits of other lengths can match text in a published name, such as
a company number. Use the ABN prefix to require an exact 11-digit lookup.
Use the published suburb, state and postcode to distinguish similar names.
These are provider details and may differ from a care home’s location. Use `--notices` alone to list every
provider in the Regulatory Notices tab, including notices with past end dates.
This filter excludes providers found only in Provider Details.

Quote registration status and dates as published. Give the initiator and
reason alongside any suspension or revocation. A provider can initiate a
revocation. Never infer misconduct, compliance or current notice status from
dates, blanks or absence. When the notice sheet has data and no rows were skipped, an empty notices
list means no notice was listed for that ABN in this snapshot. If the sheet
contains only headers, a provider lookup retains the registration and flags
notices as unknown in `meta.scope`. The `--notices` command exits 6 in that case. No individual worker records or audit history.

Report the compilation stamp (zone unspecified), UTC retrieval time, source
link and counts from `meta`. Each provider in `results` includes the notices
for that ABN. Report `skipped_count` and the names, sheets and rows in
`meta.skipped`. If rows were skipped, notice coverage is uncertain and a
search with no readable match fails. Null or omitted fields are unknown. Exit 2 means invalid input
or no match, 4 blocked or rate limited, 5 fetch failure and 6 changed,
unreadable or future-dated register.

Under the [Commission's default terms](https://www.agedcarequality.gov.au/copyright),
personal or internal organisational use only. No commercial use or supply to
others. Check specific licences and third-party rights before reuse. Retain
copyright notices, logos, source attribution and a prominent link where supply
is authorised. See [source notes](references/source-notes.md).

The Commission’s robots.txt does not exclude this workbook or set a crawl delay.
