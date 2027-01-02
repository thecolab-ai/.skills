---
name: sa-sports-vouchers
description: "Find approved South Australian Sports Vouchers Plus providers by suburb, postcode, sport, music activity or provider name. Returns published activity and location labels. No voucher balance, eligibility assessment or enrolment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Office for Recreation, Sport and Racing, Government of South Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.sportsvouchers.sa.gov.au/find-a-club"
  thecolab.allowed_domains: "www.sportsvouchers.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian Sports Vouchers Plus providers

Search the [official finder](https://www.sportsvouchers.sa.gov.au/find-a-club)
by any combination of name, location and activity. At least one filter is
required. Each matches part of its field, ignoring case. A suburb may match
surrounding suburbs and a sport may match another activity containing that term.

```sh
python3 scripts/cli.py --location Whyalla --activity cricket
python3 scripts/cli.py --name "Glenelg Baseball Club" --json
python3 scripts/cli.py --location 5045 --json
```

- Report the source, UTC retrieval time, matching listings and directory count.
  The source gives no update date. It may be stale. One request checks both
  server counts and rejects truncated or paginated data.
- Keep activity and location wording together. Multiple locations belong to
  the provider. The finder does not confirm each activity at each site.
  Similar or identical rows can be separate listings. Never count them as
  distinct organisations.
- A null activity or empty location list means unknown. Include counts of
  unknown fields among possible matches after excluding definite mismatches.
  A missing field required by a filter makes coverage partial. Report this
  and any unreadable records by name or position.
- Confirm participation and availability with the provider. No enrolment,
  balance, redemption, age or eligibility checks. Exit 2 means invalid input
  or no match, including when optional fields are unknown. Exit 4 means
  blocked, 5 unavailable and 6 a directory or parsing failure, including
  no verified match when unreadable records were skipped.

## Reuse

Credit the Office for Recreation, Sport and Racing, Government of South Australia,
Sports Vouchers Plus, Find a Provider, with the retrieval date and link. The
[office copyright statement](https://www.orsr.sa.gov.au/footer/copyright) covers
its own site under CC BY 3.0 Australia with exceptions for images, trademarks
and the Piping Shrike. It requests attribution to Government of South Australia
2011. No licence for this separate directory was found. Check rights before
redistribution or commercial use. [Source notes](references/source-notes.md).
