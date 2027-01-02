---
name: nz-msd-oia
description: "Find New Zealand Ministry of Social Development (MSD) Official Information Act responses by month and topic. Returns dated PDF and spreadsheet links for selected OIA releases, not document contents, every request or recent unpublished replies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/official-information-responses/responses-to-official-information-act-requests.html"
  thecolab.allowed_domains: "www.msd.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MSD Official Information Act responses

From the repository root, list indexed months or search one month from the [MSD OIA archive](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/official-information-responses/responses-to-official-information-act-requests.html).

```bash
python3 skills/nz-msd-oia/scripts/cli.py --json
python3 skills/nz-msd-oia/scripts/cli.py --month 2026-07 --title "bond grants" --json
python3 skills/nz-msd-oia/scripts/cli.py --month 2026-01 --title "JS-HCD"
```

- Give the last indexed month. This is a selected archive and can lag by months. Missing months or titles cannot establish that MSD received no requests.
- Omit `--title` for all file links on a month's page. Matching is a case-insensitive substring of the listed title. Data attachments can have different titles. Check the full month for related files.
- Keep dates, titles, file labels and URLs together. Dates are as listed by MSD, with no time of day. When a listed date is malformed, keep the warning and `raw_date`. The release date is unknown. A missing date or unrecognised file label is also flagged. Keep any `heading_warning` when quoting the archive month. If a valid date conflicts with the archive month, quote both with the warning. A release can span several links. `total_links` counts all listed links before filtering. `unique_files` counts distinct readable URLs before filtering. Report `partial`, `skipped_count` and `skipped` for any unusable links. `matched` counts returned links. Never use these as request totals.
- The CLI reads index pages only. It does not check the downloads or extract document contents. See [source notes](references/source-notes.md) for metadata and limitations.

[MSD copyright](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html) permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. Attribute the Ministry of Social Development. Logos, emblems, trademarks, photos, imagery and site design require permission. Results and fixture excerpts use selected and reformatted Crown copyright listing data.

MSD’s robots.txt excludes /search/, which this archive lookup does not use.
