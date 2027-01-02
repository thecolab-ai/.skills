---
name: nz-vaping-compliance
description: "How many vape and tobacco shop checks, under-18 test purchases (controlled purchase operations) and infringement fines were recorded in New Zealand, by quarter and year since 2024, from the Ministry of Health's vaping compliance page. Use for questions about enforcement of vaping and smokefree sales rules, retailer inspections, or how activity compares with last year. National totals only. Does not name shops, cover regions, list prosecutions, work out a compliance rate or explain the law on selling vapes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Health"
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
  thecolab.source_url: "https://www.health.govt.nz/regulation-legislation/vaping-herbal-smoking-and-smokeless-tobacco/compliance-monitoring"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ vaping and tobacco compliance

Reads the [Ministry of Health compliance page](https://www.health.govt.nz/regulation-legislation/vaping-herbal-smoking-and-smokeless-tobacco/compliance-monitoring)
and the three CSV files it links to.

```bash
python3 skills/nz-vaping-compliance/scripts/cli.py latest --json
python3 skills/nz-vaping-compliance/scripts/cli.py quarters --measure infringements --year 2026 --json
python3 skills/nz-vaping-compliance/scripts/cli.py quarters --quarter Jul-Sep --json
python3 skills/nz-vaping-compliance/scripts/cli.py totals --json
```

- `latest` gives the newest published quarter for each measure. `quarters` gives every quarter since 2024.
  `totals` gives the calendar-year totals the Ministry prints, with `year_to_date` marked.
- `--measure` is `visits`, `controlled-purchases` or `infringements`. `--quarter` is a calendar quarter
  (`Jul-Sep` or `Q3`). An unknown measure, quarter or year is an error that lists the choices.
- Always say the quarter. `latest_data` is the last day of the newest quarter with a figure, `page_updated`
  is when the Ministry last changed the page, and `retrieved_at` is UTC.
- A `null` value is a blank cell in the source: not published yet, not zero.
- The Ministry revises earlier quarters, so an older news story can differ from this answer.
- The three measures count different activities. Do not divide one by another to get a compliance rate.
- If `partial` is true, name what is in `skipped_records`. If `stale` is present, say the series is old.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 page or file changed.

Ministry content is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified
([copyright page](https://www.health.govt.nz/about-this-site/copyright)). Credit the Ministry of Health.
See [source notes](references/source-notes.md) for how the files are found and checked.
