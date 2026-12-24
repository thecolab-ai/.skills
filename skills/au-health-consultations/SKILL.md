---
name: au-health-consultations
description: "Search open Australian Department of Health and Therapeutic Goods Administration (TGA) consultation listings for policy proposals, surveys and forms by title and closing date. These public registers cover only the two agencies. No submissions or health advice. Non-commercial use only."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Department of Health, Disability and Ageing and Therapeutic Goods Administration"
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
  thecolab.source_url: "https://consultations.health.gov.au/consultation_finder/?st=open"
  thecolab.allowed_domains: "consultations.health.gov.au,consultations.tga.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Health and TGA consultation listings

Search public activities listed as open in the
[Health finder](https://consultations.health.gov.au/consultation_finder/?st=open)
and [TGA finder](https://consultations.tga.gov.au/consultation_finder/?st=open).
Use Python 3.10+ with time zone data and internet access. Leave at least
five seconds between runs to respect the sites' crawl delays.

```bash
python3 skills/au-health-consultations/scripts/cli.py find --by 2027-01-31 --json
python3 skills/au-health-consultations/scripts/cli.py find "dietary supplements" --hub tga
python3 skills/au-health-consultations/scripts/cli.py find "Cost Recovery" --hub health --json
```

Omit filters for all listings. Title matching is a case-insensitive
substring. `--by` includes the closing day. Quote the dates exactly as
calendar dates. The feeds give no clock time or zone. Check the linked
page for exact deadlines, eligible audiences and extensions.

**Open activities include forms and surveys.** Some show distant end dates
such as 2100. A policy consultation may be classified as an online survey.
The published type alone cannot establish the purpose or eligibility.
No forms are opened or submitted.

JSON uses `scripts/provenance.py`. `meta.sources` gives each hub's total,
source page and UTC retrieval time. The combined total precedes filtering.
A successful search can match zero activities in verified listings.
A count mismatch or unreadable hub fails the lookup. Report skipped activities from the note. Invalid filters exit
2, missing time zone data 3, blocked requests 4, network failures 5 and
invalid, stale or incomplete data 6. See [source checks](references/source-notes.md).

## Non-commercial use only

Read the [Health terms](https://consultations.health.gov.au/terms_and_conditions/)
and [TGA terms](https://consultations.tga.gov.au/terms_and_conditions/).
[Department copyright](https://www.health.gov.au/using-our-websites/copyright)
restricts copying to unaltered personal or internal organisational use with
notices retained, subject to statutory exceptions. Commercial use is
prohibited. Republishing on another website requires written permission.
Keep activity titles unchanged and credit the relevant hub.
