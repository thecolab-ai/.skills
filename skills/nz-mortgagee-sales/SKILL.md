---
name: nz-mortgagee-sales
description: "Look up New Zealand mortgagee sales, forced sales and special projects on Mortgagee Sales Specialists by address or sale label. Returns advertised terms, past auction and tender date flags and selected sold property cards. Personal non-commercial reference only. No verified availability, sale prices or nationwide coverage."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Mortgagee Sales Specialists"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://mortgageespecialists.co.nz/listings"
  thecolab.allowed_domains: "mortgageespecialists.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ mortgagee and forced sale listings

For **personal, non-commercial reference**. Read one team's [listings](https://mortgageespecialists.co.nz/listings) and its selected sold properties.

```bash
python3 skills/nz-mortgagee-sales/scripts/cli.py listed mortgagee --json
python3 skills/nz-mortgagee-sales/scripts/cli.py listed Aranui --json
python3 skills/nz-mortgagee-sales/scripts/cli.py sold Hillcrest --json
```

- Search a phrase in the address, title or badge, ignoring case. Whole words also match advertised terms and individual property details such as `Price by Negotiation`, `2 Bed` or `Apartment`. Omit the query for all `listed` cards. A `sold` search needs a phrase. Omit `--json` for text.
- When `meta.partial` is true, report the number and names of skipped cards from `meta.skipped_count` and `meta.skipped`. They count towards `section_total`.
- Always identify the team and section. Use the displayed badge and title. This site includes other sale types and special projects. Never infer a mortgagee sale from the section, a person's circumstances from an address, or a national total from the results.
- **Availability is unknown.** The Current Listings section includes past dates. Report `terms` as advertised, flag `event_time_passed` when true and check the linked source for changes. A null event means no event time given. Times assume mainland NZ local time with daylight saving. The website specifies no zone.
- Neither section gives a page date. The retrieval time is UTC. The sold section is a selection without sale dates or prices. Counts and `paging_complete` cover only the chosen unpaged section. A missing match leaves the outcome unknown.
- [Terms of use](https://mortgageespecialists.co.nz/terms) reserve copyright to Mortgagee Sales Specialists or its licensors. Reproduction, distribution or use beyond personal, non-commercial reference requires prior written consent. Information is general, can change without notice and should be independently verified. No legal, financial or professional advice.

See [source notes](references/source-notes.md) for what is checked.

A blank current or sold grid exits 6 because the publisher gives no verified zero signal.
