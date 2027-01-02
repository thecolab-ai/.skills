---
name: auckland-rail-closures
description: "Check Auckland Transport’s published New Zealand rail closure calendar by line and date. Find planned partial closures, full closures, night works and replacement bus notes. Excludes real-time disruptions, departures and route planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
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
  thecolab.source_url: "https://at.govt.nz/bus-train-ferry/service-announcements/planned-rail-closures"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Rail Closures

Check the [AT planned rail closures calendar](https://at.govt.nz/bus-train-ferry/service-announcements/planned-rail-closures) for published line works in Auckland. Use `at-transport` for current service alerts and departures.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --line "South City" --date 2027-01-03 --json
python3 scripts/cli.py --date 2027-01-29 --line "Onehunga West"
```

- Dates use YYYY-MM-DD in Pacific/Auckland. A date matches the published night or inclusive range, without guessing an overnight end time. The line filter matches a case-insensitive name fragment. Omit both filters to discover which months and lines are published.
- Each result is one notice. Preserve the month, original dates, scope, text, `line_notes` from the same closure heading and warnings. Adjacent months can describe the same work differently. When descriptions overlap, report both and leave the exact extent unknown. Use [Train Line Status](https://at.govt.nz/bus-train-ferry/train-services/train-line-status) for day-of-travel changes.
- This reads the HTML notices and links to the monthly PDFs. It does not interpret maps. `latest_data` is AT's page update date. Retrieval is UTC. Past entries may remain on the page. A missing date or line provides no evidence that trains run.
- Exit 2 covers invalid filters and no matching published notice, 4 blocked access, 5 network failure and 6 changed or expired calendars. For calendar checks see [source notes](references/source-notes.md).

## Use and attribution

The [AT platform terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use) limit access to personal and domestic service enquiries and authorised business with AT. The [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement) allows a single copy for personal, non-commercial use. Reproduce information accurately, acknowledge Auckland Transport and its copyright, and avoid misleading or derogatory use. Marks require permission.
