---
name: nz-stats-release-calendar
description: "When will Stats NZ publish New Zealand CPI, GDP, employment or trade data? Search the upcoming official release calendar by title or release month for scheduled dates and times in NZST or NZDT. Excludes historical figures, past release dates and one-off reports."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/release-calendar/calendar-export"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Stats NZ release dates

From the repository root, search the [release calendar](https://www.stats.govt.nz/release-calendar/) by scheduled publication month or title.

```bash
python3 skills/nz-stats-release-calendar/scripts/cli.py --title "Consumers price index" --json
python3 skills/nz-stats-release-calendar/scripts/cli.py --title "Gross domestic product"
```

- Omit filters to list all upcoming events. Each call reads the whole calendar once. Space calls at least 10 seconds apart per [robots.txt](https://www.stats.govt.nz/robots.txt).
- Use a case-insensitive title fragment. For employment figures try “Labour market statistics”. Check the full title for regional series or different reporting periods.
- Combine with `--month YYYY-MM` for the **release month** in Pacific/Auckland. The reporting period is in the title. Give both the title and scheduled time (NZST or NZDT). For figures use `stats-nz`.
- Only scheduled information releases appear. This export cannot confirm actual publication, past dates or one-off reports. Dates can change. Cite the retrieval time in UTC and the [calendar export](https://www.stats.govt.nz/release-calendar/calendar-export).
- A missing match gives an error. Check `first_upcoming` and `last_upcoming` in JSON metadata for the limits of the current list. See [source notes](references/source-notes.md) for timestamp and completeness checks.

[Stats NZ copyright](https://www.stats.govt.nz/about-us/copyright/) permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified. Photos, graphics, logos and material with separate conditions are excluded. Attribute Stats NZ and identify changes. The results and trimmed calendar fixture adapt Stats NZ data under CC BY 4.0.
