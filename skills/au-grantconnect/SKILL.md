---
name: au-grantconnect
description: "Australian Government grants currently listed on GrantConnect. Search by keyword or GO ID for agency, category, closing time and opportunity link. Excludes awards, forecasts and eligibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Government Department of Finance"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.grants.gov.au/Go/List"
  thecolab.allowed_domains: "www.grants.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Government grant opportunities

Read the [GrantConnect current list](https://www.grants.gov.au/Go/List) in closing order. Search all words across agency, title, description or category, or supply an exact GO ID. A match can come from the description even when the words are absent from the returned title.

```bash
python3 skills/au-grantconnect/scripts/cli.py --keyword health --json
python3 skills/au-grantconnect/scripts/cli.py --keyword health --page 2 --json
python3 skills/au-grantconnect/scripts/cli.py --go-id GO8141
```

Omit the filter to browse. Each call reads one live page of up to 15 opportunities. Check `meta.total`, `partial` and `next_page`, preserving the filter when paging. A final page can still be part of a larger result. Listings can move between requests.

Quote the GO ID, agency, title, category, printed closing time and opportunity URL. Times use ACT local time with daylight saving (`Australia/Sydney`). JSON includes the UTC offset in `closes_at`, or null for an explicit `Ongoing`. GrantConnect gives no list update date, so `meta.data_date` is null. Include the UTC retrieval time. The detail link leads to the public opportunity. This lookup omits truncated descriptions, application submission, award decisions and eligibility assessments.

No matches or invalid arguments exit 2. Blocks and network failures exit 4 or 5. An incomplete list, changed format or expired deadline exits 6. See [source notes](references/source-notes.md).

Credit GrantConnect, Australian Government Department of Finance. The [terms of use, section 5](https://www.grants.gov.au/infolinks/termsofuse) specify CC BY 3.0 Australia except for the Commonwealth Coat of Arms and where otherwise noted. Other owners may require separate permission for their material.
