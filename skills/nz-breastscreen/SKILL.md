---
name: nz-breastscreen
description: "Look up BreastScreen Aotearoa mobile mammography visits by town or region in New Zealand. Returns Health NZ's published date windows, venues and incomplete schedule warnings. Excludes fixed clinics, booking, eligibility and medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.source_url: "https://www.healthnz.govt.nz/health-topics/keeping-healthy/cancer-screening/breast-screening/breast-screening-clinic-locations"
  thecolab.allowed_domains: "www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mobile BreastScreen visits

Read the [Health NZ location page](https://www.healthnz.govt.nz/health-topics/keeping-healthy/cancer-screening/breast-screening/breast-screening-clinic-locations).
The site's [robots.txt](https://www.healthnz.govt.nz/robots.txt) disallows
automated access to this path. Check that your use is allowed.
Run from this skill directory.

```bash
python3 scripts/cli.py --search 'Snells Beach'
python3 scripts/cli.py --search Newtown --json
python3 scripts/cli.py --search Pukekohe
```

Search matches any part of region, community or location ignoring case, apostrophes
and macrons. Check all matches. Omit the filter for the complete mobile
tables. Fixed clinics and assessment locations are excluded.

- Report the page update date, source URL and retrieval time in UTC.
  This schedule may be outdated. Preserve regional warnings and TBC
  wording. Include `meta.schedule_phone` for mobile enquiries when published.
  Missing venues or dates stay unknown.
- Dates are New Zealand local windows. Mark past windows. A window gives
  no assurance of service every day or of appointment availability.
  Never infer eligibility, recommend screening or book appointments.
- Counts refer to distinct schedule rows. One row can have multiple
  visits. Identical rows repeated under two years are shown once with
  both headings. A no-match result leaves visits unknown.
- If partial, report regional warnings and any `meta.skipped_count` and
  `meta.skipped` entries. The listed count covers readable rows only.
- Credit © Health New Zealand | Te Whatu Ora or the Crown. Indicate
  filtering and reformatting. The [copyright terms](https://www.healthnz.govt.nz/copyright)
  specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with
  exceptions for photos, illustrations, logos and marked third-party works.

See [source notes](references/source-notes.md).
