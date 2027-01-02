---
name: nsw-beach-grades
description: "Look up annual NSW Beachwatch Beach Suitability Grades by swimming site in New South Wales, Australia. Use for year-by-year water quality history, not today's pollution forecast, lab results or swimming advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NSW Beachwatch"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api.beachwatch.nsw.gov.au/public/sites/geojson"
  thecolab.allowed_domains: "api.beachwatch.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW beach grades

Run from the skill folder with Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 scripts/cli.py --site "Rose Bay Beach"
python3 scripts/cli.py --site Bondi --json
```

Prefer an exact Beachwatch name. A unique substring also works, ignoring case, accents, quotes and dash styles.
If multiple sites match, use a full name. Only sites in the public directory
can be queried. For today's pollution forecasts use nsw-beachwatch.

Report the site, source year and annual grade together. These are historical
classifications. Never infer today's conditions or declare a location safe.
JSON returns readable years newest first in `results`. Confirm the site with
`meta.site_id` and the directory latitude and longitude where available. Check `meta.stale`
and `latest_graded_year`. For “Follow up” and “Not available”, preserve
`source_label` and report no grade (`annual_grade` is null). A partial
response can have ungraded rows, gaps in `missing_years` or malformed
directory entries or grade rows. Report `meta.skipped_count` and `meta.skipped`
when present. See the
[source notes](references/source-notes.md) for dates, checks and limitations.

Credit NSW Beachwatch. The [feed conditions](https://beachwatch.nsw.gov.au/waterMonitoring/beachwatchDataFeeds)
state Crown copyright unless otherwise credited and CC BY 4.0 subject to
exemptions. This skill selects a site, reformats the export and flags gaps.

A header-only CSV exits 6. Published years marked ungraded remain in the results.
