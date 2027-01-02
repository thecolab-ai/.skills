---
name: nsw-perisher-lifts
description: "Check the Perisher Lift Report in New South Wales, Australia for lift status labels, access notes, listed hours and resort totals with area and lift filters. Report age is unknown. Excludes trail conditions and tickets."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "perisher"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Perisher Blue Pty Ltd"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.perisher.com.au/reports-cams/reports/lift-report"
  thecolab.allowed_domains: "www.perisher.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Perisher lift report

Read the [resort report](https://www.perisher.com.au/reports-cams/reports/lift-report)
once from this directory. Leave at least two seconds between requests.

```bash
python3 scripts/cli.py --area Guthega
python3 scripts/cli.py --lift "Ridge Quad" --json
```

Omit both filters to list all lifts. Area uses the full section name and lift
uses a substring, including any access note. Both ignore case and can be combined.

**The report is undated.** Always give its URL, UTC retrieval time and unknown
age. Quote the heading (`meta.heading`) to distinguish expected openings from
the current status report. Conditions and operations may have
changed. The listed hours are local to Perisher (Australia/Sydney, AEST or
AEDT depending on date). Closed lifts also have hours. Preserve the full lift
name including restrictions. This lookup cannot confirm whether a lift is
running now.

The status totals cover the whole report even with filters. If partial,
include any skipped lifts, warnings and unknown hours. See
[source notes](references/source-notes.md) for field meanings and failures.

[Website terms, clause 4](https://www.perisher.com.au/images/Website_TC_Master_FINAL_040917_copy.pdf)
allow access, display, printing and downloading on personal devices for the
user's own non-commercial use only. No commercial promotion. Other copying,
storage, linking and redistribution require specific prior written consent
unless permitted by law or the terms. The code licence excludes resort data.
