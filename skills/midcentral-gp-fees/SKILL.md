---
name: midcentral-gp-fees
description: "Look up MidCentral New Zealand GP fees by age band and find practices marked Currently Enrolling in THINK Hauora's table for Manawatu, Horowhenua, Kapiti or Tararua. No appointments, personalised prices or medical guidance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington,manawatu-whanganui"
  thecolab.category: "health"
  thecolab.source_owner: "THINK Hauora"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.thinkhauora.nz/general-practice-fees"
  thecolab.allowed_domains: "www.thinkhauora.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MidCentral general practice fees

Read [THINK Hauora's fee table](https://www.thinkhauora.nz/general-practice-fees)
for practice names, regions, NZD fees by age in years and the Currently
Enrolling filter. The examples run from this directory.

    python3 scripts/cli.py --json
    python3 scripts/cli.py --find Otaki
    python3 scripts/cli.py --region Manawatū --enrolling --json

`--find` matches part of a practice or region name. For geographic questions
use `--region` to match only the region field. For example, Tararua Medical
Centre is listed under Horowhenua. Filters combine and ignore case, macrons,
quote styles and dash styles. Omit filters for the full table. Include the
practice link, source URL, retrieval time in UTC, returned count and
table total. Give the names of skipped rows if partial.

- Keep the age bands and published prices intact. A dash means the
  fee is unknown. Only an explicit zero is a listed zero price.
- `csc_scheme` records the Community Services Card scheme column. True
  means a tick, false a cross and null an unverified or absent icon.
  The age columns do not give a separate cardholder price.
- The linked practice pages describe enrolled patient fees. Charges
  can vary for casual visits, hours, services and Community Services
  Card holders. Do not calculate a bill or infer eligibility.
- No update date is given. A positive marker means the practice
  appears under Currently Enrolling. An absent marker leaves current
  availability unknown. Confirm details directly with the practice.
  No bookings, enrolments or clinical advice.

The [source page](https://www.thinkhauora.nz/general-practice-fees)
states that THINK Hauora reserves all rights. No open licence or
commercial reuse permission was found. MIT covers the code.
See [source notes](references/source-notes.md).
