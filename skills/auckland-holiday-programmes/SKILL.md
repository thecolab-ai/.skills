---
name: auckland-holiday-programmes
description: "Find Auckland Council school holiday programmes in New Zealand by leisure centre. Look up the advertised age range, dates, care and activity hours, enrolment channel and daily schedule PDF link. No individual prices, enrolment or availability check."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "government"
  thecolab.source_owner: "Auckland Council Pools and Leisure"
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
  thecolab.source_url: "https://www.aucklandleisure.co.nz/school-holiday-programmes-for-kids-and-teens/"
  thecolab.allowed_domains: "www.aucklandleisure.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Council holiday programmes

Use the [programme directory](https://www.aucklandleisure.co.nz/school-holiday-programmes-for-kids-and-teens/)
to find centres and their addresses. Try a unique centre name fragment first. If no name matches,
`--centre` also checks the address, including the suburb. Case and macrons are optional.

```bash
python3 skills/auckland-holiday-programmes/scripts/cli.py --json
python3 skills/auckland-holiday-programmes/scripts/cli.py --centre Howick --json
python3 skills/auckland-holiday-programmes/scripts/cli.py --centre "East Coast Bays" --json
python3 skills/auckland-holiday-programmes/scripts/cli.py --centre Birkenhead --json
```

- Cite the centre page, schedule link and UTC retrieval time. The directory
  has no independent total. A listed centre may lack a current schedule.
  `latest_data` is the programme start in Auckland local time (NZST/NZDT).
  The council gives no page update date.
- Give the age range in years and preserve the centre's full hours wording.
  The date range can include closures. The schedule PDF may distinguish
  structured programme hours from advertised activity hours, as Howick
  did for summer 2026–27. Check the PDF for individual days and prices.
  The CLI returns its link only.
- An enrolment channel describes the centre's published method.
  Null means unknown. For example, Birkenhead paired summer dates
  with spring enrolment text at verification. Never infer places, open
  enrolment or subsidy eligibility. This lookup cannot enrol anyone.

© Auckland Council. See the [site terms](https://www.aucklandleisure.co.nz/terms-and-conditions)
and [holiday programme conditions](https://www.aucklandleisure.co.nz/terms-and-conditions/holiday-and-recreation-programmes-terms-and-conditions).
The conditions restrict unauthorised commercial activity at programme sites.
No open data licence is stated. Check permission for reuse or republication.

See [source notes](references/source-notes.md).

An empty locations section or a grid of empty placeholders returns no
rows with an availability warning. Unrecognised markup exits 6. Check
`meta.skipped_count` and `meta.skipped` for incomplete cards. Address
lookup requires a complete directory. Ambiguous or unmatched searches
in a populated, complete directory exit 2. A `closure_notice` takes precedence over
seasonal details. Report it with the centre page and leave programme dates,
hours and any proposed alternative location unconfirmed.
