---
name: far-north-water-outages
description: "Read Far North District Council water outage updates in New Zealand. Search by street or town in unplanned, planned and resolved lists with restoration times as printed. No live supply status, safety or address checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Far North District Council"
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
  thecolab.source_url: "https://www.fndc.govt.nz/Services/Water/Water-outage-updates"
  thecolab.allowed_domains: "www.fndc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Far North water outage updates

Read the [Far North District Council text lists](https://www.fndc.govt.nz/Services/Water/Water-outage-updates). Include the council, section, source URL, wording and UTC retrieval time. **Current service, water safety and coverage at a particular address are unknown.** These lists may lag changes or omit outages.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --section unplanned --json
python3 scripts/cli.py --section resolved --find Opononi --json
```

- `--section` accepts `unplanned`, `planned` or `resolved`. Omit it for all three. `--find` matches a substring of notice text ignoring case, macrons and quotes. Dashes match spaces. Common street abbreviations such as Rd, Ave and Dr match their full forms, and `&` matches `and`. A missing match gives an error. Notices change frequently and a past example may disappear.
- Repeat the dates and times as printed in the New Zealand context (Pacific/Auckland). Resolved rows also expose `restored_at_text` and `location` from the notice. Leave missing years unknown. `latest_data` is the page edit timestamp, which can predate entries. The update time of the list itself is unknown.
- `kind` distinguishes a notice from an explicit council empty statement. `meta.total` and `returned` count both kinds before and after filters. `listed_notices` counts notices across all three lists. Only notices match text searches. A blank resolved list cannot verify the history. Report the partial warning for combined results in that case. Counts then cover only planned and unplanned entries. An unverified miss or resolved-only request exits 6.
- If a notice is malformed, report the partial warning, `meta.skipped` and `meta.skipped_records`. Counts cover readable entries. A search miss with skipped notices exits 6.
- `paging_complete` covers the single page of text lists. No map, archive, supply boundaries or boil water advisories. See [source notes](references/source-notes.md).

## Reuse

© Far North District Council. The [website terms](https://www.fndc.govt.nz/Council/Performance-and-transparency/terms-and-conditions) prohibit misuse and unauthorised uploads or changes. No open licence or express commercial reuse permission found for these updates. Check rights before redistribution.
