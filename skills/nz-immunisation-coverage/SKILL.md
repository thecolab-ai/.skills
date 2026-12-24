---
name: nz-immunisation-coverage
description: "Look up New Zealand quarterly childhood immunisation coverage by age milestone, district or region and published ethnicity group. Returns eligible counts, fully immunised counts and percentages. No individual records, vaccine advice or annual coverage."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.source_url: "https://www.healthnz.govt.nz/about-us/health-data/data-sets-and-collections/immunisation-data-and-statistics/immunisation-coverage"
  thecolab.allowed_domains: "static.info.content.health.nz,www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Childhood immunisation coverage

Read the latest quarterly download on the [Health NZ index](https://www.healthnz.govt.nz/about-us/health-data/data-sets-and-collections/immunisation-data-and-statistics/immunisation-coverage).
[robots.txt](https://www.healthnz.govt.nz/robots.txt) disallows automated access to this path.
Check that your use is allowed. Run from this skill folder.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --area Northland --months 24 --group Maori
python3 scripts/cli.py --area Auckland --months 6 --group Pacific --json
```

- Defaults to National total, all seven milestones, Total group.
  Give an exact district or region name. Case and macrons are optional.
  Straight and curly apostrophes match.
  Use months 6, 8, 12, 18, 24, 54 or 60 (5 years).
- Other group labels are Māori, Pacific, Asian, European or Other,
  Non-Māori, Non-Pacific and Non-Māori Non-Pacific. Groups can overlap.
  Never add groups or infer suppressed figures. The workbook's n/s
  appears as suppressed with null counts and percentage.
- Eligible children reached that age in the three months ending on the
  stated date. Fully immunised means completed age-appropriate
  immunisations by that age. The percentage is the published rate.
  National totals include addresses unassigned to a district.
- Give quarter end, extraction date (NZ calendar), workbook link and
  UTC retrieval time. Data may be outdated. Excludes annual figures,
  individual records, immunisation advice and bookings.
- Credit © Health New Zealand | Te Whatu Ora or the Crown. Indicate
  filtering and formatting. [Copyright terms](https://www.healthnz.govt.nz/copyright)
  specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
  photos, illustrations, logos and identified third-party works.

See [source notes](references/source-notes.md).

If a count or rate is missing or invalid, that group and milestone has null measures and null suppression status. Warnings name affected groups across the workbook and `meta.partial` is true.
