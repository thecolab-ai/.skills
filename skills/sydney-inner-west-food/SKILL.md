---
name: sydney-inner-west-food
description: "Look up Inner West Council’s regular food relief listings in Sydney, Australia, including food pantries, meals, locations, costs and access conditions where published. No live availability, Christmas arrangements or financial assistance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Inner West Council"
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
  thecolab.source_url: "https://www.innerwest.nsw.gov.au/community-support/support-and-food-services"
  thecolab.allowed_domains: "www.innerwest.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney Inner West food support

Use the regular **Food Supports** section of [Inner West Council's directory](https://www.innerwest.nsw.gov.au/community-support/support-and-food-services).

```bash
python3 scripts/cli.py services --json
python3 scripts/cli.py services Ashfield
python3 scripts/cli.py services "Together2" --json
```

- Omit the query to list every regular entry. A query matches a case-insensitive substring in the service name or details, including areas mentioned for deliveries. A text match may refer to a service area or transport stop. Check the location in the listing.
- Keep service-specific hours, amounts in AUD, access conditions and location together. Preserve multiple schedules. A referral without a location or time is not a walk-in service listing. Omitted details are unknown.
- State the council page date, UTC retrieval time and source link. Times are local to Sydney (AEST or AEDT). Holiday changes, closures and live availability are unknown. This lookup excludes the separate Christmas meal and financial support sections on the same page.
- JSON reports listed and matched counts for this single section. Invalid or unmatched searches exit 2. Missing Sydney time-zone data exits 3, blocked requests 4, network failures 5 and changed pages 6.
- The [robots file](https://www.innerwest.nsw.gov.au/robots.txt) requests a 10-second crawl delay and excludes search paths. Space calls accordingly and reuse one listing for multiple questions.

© Inner West Council. The listing gives no explicit reuse licence. See the [council privacy policy](https://www.innerwest.nsw.gov.au/privacy) and [source notes](references/source-notes.md).
