---
name: tauranga-wastewater-overflows
description: "Find posted Tauranga, New Zealand wastewater overflow incidents by street, suburb or event date and read the reported impacts and council actions by notice ID. Historical notices only. No live fault status, swimming safety or water quality verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty"
  thecolab.place: "tauranga"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Tauranga City Council"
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
  thecolab.source_url: "https://www.tauranga.govt.nz/services/water/water-faults-and-issues/wastewater-overflow-notifications"
  thecolab.allowed_domains: "www.tauranga.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tauranga wastewater overflow notices

Read [Tauranga City Council's public list](https://www.tauranga.govt.nz/services/water/water-faults-and-issues/wastewater-overflow-notifications).
These are historical incident reports. They cannot establish current water
quality, swimming safety or whether a fault remains open.

Run from this directory. All queries accept `--json`.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --search "Gate Pa" --json
python3 scripts/cli.py --date 2026-12-19 --json
python3 scripts/cli.py --id 16412 --json
```

- With no filters, return all visible notices. Search matches part of
  the title, summary or council area tag, ignoring case and macrons.
  The area tag can differ from the suburb in the summary. Preserve both.
- `--date YYYY-MM-DD` selects the local **event** date. Combine with
  `--search` to require both. The council may post a notice days later.
- Supply `--id` alone with an ID from the list to fetch the report, action
  heading, action text and posting date. IDs can leave the list. Preserve
  uncertainty and tenses in the text, even when a heading suggests completion.
- Quote the event time (Pacific/Auckland), posting date if available,
  notice URL, council copyright and UTC retrieval time. `latest_data`
  is the latest readable event on the list. The index has no update date.
  No match only describes the displayed list. Archive coverage is unknown.
  Give `returned` out of `total` and name and count any skipped cards.

## Reuse

© Tauranga City Council. The [terms of use](https://www.tauranga.govt.nz/terms-of-use)
allow personal, informational, non-commercial use with source and copyright
acknowledged. Reproduce accurately and avoid misleading or derogatory use.
Link to the unaltered site. Republishing or reformatting on another site
requires express written permission. Third-party rights apply.

See [source notes](references/source-notes.md).
