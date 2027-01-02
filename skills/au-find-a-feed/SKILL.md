---
name: au-find-a-feed
description: "Find NSW and ACT food relief in Australia by suburb or service name. Look up Find a Feed pantry, food van, soup kitchen and community meal schedules, listed costs and access conditions. No national coverage, eligibility decisions or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,act"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Uniting Church Synod of NSW and the ACT"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://findafeed.uca.org.au/"
  thecolab.allowed_domains: "findafeed.uca.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Find a Feed in NSW and the ACT

Look up one category in the [Uniting Church directory](https://findafeed.uca.org.au/).
It covers participating services in NSW and the ACT. Other food relief
providers may exist. Use Python 3.10+ with Australia/Sydney time zone data
and the repository's lib/nzfetch.py.

```bash
python3 skills/au-find-a-feed/scripts/cli.py list food-pantries --match Gungahlin --json
python3 skills/au-find-a-feed/scripts/cli.py details food-pantries/gungahlin-mustard-seed-food-pantry-gungahlin-uniting-church --json
python3 skills/au-find-a-feed/scripts/cli.py list food-vans --match Blacktown --json
```

- Choose food-pantries, food-vans, soup-kitchens or community-meals.
  Omit --match for the full category. Matching checks a case- and accent-insensitive
  substring of the heading or summary locally, including street names and
  postcodes where printed. Dashes count as spaces. A match can appear in
  a closure notice. Check the context and read the full details.
  Report partial listings and unknown summaries with the named warnings.
- Copy the entire id into details. **Read the detail before reporting times,
  costs or access conditions.** Summaries can omit closures, booking rules
  and charges. Preserve the wording of where_when_cost, who_can_come and
  how_to_connect. Include the introductory description when present.
  Missing information is unknown. Never infer free access,
  eligibility, supplies or a confirmed opening from a listing.
- Give the warning, source URL and UTC retrieval time. The directory asks
  people to contact the service before travelling. Costs are AUD. Use local
  times at the service (AEST or AEDT as applicable). A service_date is
  returned for a labelled ISO event date. Check all dates in the text.
  The source publishes no listing update timestamp.

JSON includes results and meta with page_total before filtering, returned,
paging_complete and null updated_at. Each command reads one unpaged page.
Exit 2 means invalid input or a miss with all cards and summaries readable,
3 missing zone data, 4 blocked,
5 unavailable and 6 changed, incomplete or expired detail.

Credit [Uniting Church Synod of NSW and the ACT](https://findafeed.uca.org.au/about/).
No explicit reuse terms, open licence or commercial grant were identified.
See [source notes](references/source-notes.md).

An empty category grid gives a partial result. Service availability remains unknown. A missing or unreadable grid exits 6.
