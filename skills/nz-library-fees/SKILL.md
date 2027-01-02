---
name: nz-library-fees
description: "Look up New Zealand public library fees in Waitaki and Ōtorohanga for borrowing, interloans, lost books, printing, copying, scanning and makerspace services. Includes overdue exceptions and card terms. No catalogue searches or renewals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,otago,waikato"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Waitaki and Ōtorohanga district councils"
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
  thecolab.source_url: "https://www.waitaki.govt.nz/Services/Fees-and-Charges/Library-fees"
  thecolab.allowed_domains: "www.waitaki.govt.nz,www.otodc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Public library fees

Run one command from this directory. Both support `--json`. Leave at
least 30 seconds between requests to Ōtorohanga.

```bash
python3 scripts/cli.py waitaki
python3 scripts/cli.py otorohanga --json
```

- Waitaki lists each charge with a separate basis. Include the free
  books and new release exception, lending library surcharges and both
  components of 3D printing. Preserve loan periods, notice stages,
  per-copy and per-side units. Variable costs have no fixed price.
- Ōtorohanga also accepts the macron. Units appear in the activity.
  Distinguish the Gold Card price from the included loans, renewals and
  Standard Card terms. Report the replacement deadline with the overdue
  policy. Preserve the service and filament charges separately.

Quote the council, copyright, source URL, July–June fee year
(`latest_data`, Pacific/Auckland) and UTC retrieval time. Include
`section`, `activity`, `basis` where present, `fee_nzd` (NZD), row
conditions and the general `meta.conditions` including GST.
Give `returned` out of `total`, naming and counting `skipped` rows
when `partial`. Missing charges are unknown. No calculations, account
access or bookings. See [source notes](references/source-notes.md).

[Waitaki](https://www.waitaki.govt.nz/About-this-site) permits personal,
informational, non-commercial use.
[Ōtorohanga](https://www.otodc.govt.nz/about-council/about-this-site/terms-disclaimers-copyright-privacy)
allows personal non-commercial use. Acknowledge the source and copyright,
reproduce accurately and avoid misleading or derogatory use. Respect
third-party rights.
