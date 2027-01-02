---
name: nz-skids
description: "Find New Zealand sKids school holiday programmes and before or after school care by location name or menu area. Read the site’s published programme hours and accompanying restrictions or referrals. No confirmed dates, vacancies, eligibility or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "sKids"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.skids.co.nz/locations/"
  thecolab.allowed_domains: "www.skids.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# sKids New Zealand programme hours

Search the [location menu](https://www.skids.co.nz/locations/) by name
or slug substring, or whole words in an area such as Lower Hutt. Matching
ignores case, accents, quotes and dash styles. Read one site using its
returned slug or unique full name. Unknown sites or missing hours sections return an error.

```bash
python3 skills/nz-skids/scripts/cli.py --search "Kāpiti Coast"
python3 skills/nz-skids/scripts/cli.py --site botany-downs --json
python3 skills/nz-skids/scripts/cli.py --site addington
```

Preserve all lines of **Programme Hours** together, including conditions,
short days and referrals to other sites. Times are local to New Zealand
(Pacific/Auckland). Some locations list only before or after school care.
Unlisted hours and school holiday provision are unknown. The menu may
omit locations. Do not infer eligibility, dates, fees or open places.

The output includes the page URL, page modification timestamp
(`latest_data`), UTC retrieval time, usable link count and matched count.
`areas` follows the menu hierarchy, without implying a catchment.
Report `skipped_count` and `skipped` for unusable menu entries.
The last edit can predate changes to the site navigation or refer to unrelated
content. The effective date of the hours is unknown.

The [sKids terms](https://www.skids.co.nz/aboutus/terms-conditions/) cover
programme attendance and fees. No open reuse licence found. See
[source notes](references/source-notes.md).
