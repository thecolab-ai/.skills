---
name: au-frugal-feeds
description: "Search Australian takeaway deal announcements from Frugal Feeds published in the last seven days by chain or headline text, with dates and source links. No verification of active offers, local prices or eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Frugal Feeds"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.frugalfeeds.com.au/category/deals/"
  thecolab.allowed_domains: "www.frugalfeeds.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Frugal Feeds deal headlines

Check recent [Deals announcements](https://www.frugalfeeds.com.au/category/deals/) from this independent Australian publisher.

```bash
python3 scripts/cli.py recent --json
python3 scripts/cli.py recent KFC
python3 scripts/cli.py recent Nandos --json
```

- Omit the query for all Deals headlines published in the last 168 hours. Supply a substring to match a chain or phrase, ignoring case and apostrophes. The category can include other promotions. Article bodies and other categories are outside scope.
- Include the full headline with conditions as printed, link, publisher and timestamps. Publication and modification times are UTC. A post's publication date can differ from its Australian calendar date. Preserve dates in headlines verbatim. Currency is AUD.
- These are announcements, possibly expired or superseded. No confirmation of validity, price, outlet participation, redemption or eligibility. The publisher may receive affiliate income.
- JSON gives the window, count listed, total matching, and newest matching publication as `latest_data`. Coverage is for that window only. A week with no posts exits 0 with empty results. A blank query, or one matching none of the week's posts, exits 2, access refusals 4, network failures 5 and stale or incomplete data 6. See [source notes](references/source-notes.md).

[Terms and conditions](https://www.frugalfeeds.com.au/terms-and-conditions/) limit use to lawful personal, non-commercial purposes unless otherwise agreed in writing. Commercial copying, reproduction, redistribution or exploitation requires prior written permission except as permitted by law. Do not scrape restricted content.
