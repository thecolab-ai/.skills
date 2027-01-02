---
name: auckland-fare-caps-and-discounts
description: "Check Auckland Transport AT HOP seven-day fare cap rules, contactless daily cap, ferry pass exceptions and concession discounts by passenger group. No fare calculations, eligibility decisions or journey planning."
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
  thecolab.source_url: "https://at.govt.nz/bus-train-ferry/fares-and-discounts/discounted-fares"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland fare caps and discounts

For personal, non-commercial use only. Run from this skill folder.

```bash
python3 scripts/cli.py cap --json
python3 scripts/cli.py discounts
python3 scripts/cli.py discounts --group student --json
python3 scripts/cli.py discounts --group SuperGold
```

- [Fare cap rules](https://at.govt.nz/bus-train-ferry/at-hop-card/7-day-fare-cap-for-auckland-public-transport)
  include different periods for HOP and contactless. Keep the tag-on and
  tag-off conditions, ferry exclusions and worked scenarios with the amounts.
  AT's general wording about mixed journeys needs the clarification in
  Scenario 1. Do not decide how much a trip will cost or count toward a cap.
- [Discounted fares](https://at.govt.nz/bus-train-ferry/fares-and-discounts/discounted-fares)
  lists concession summaries. Match part of a group heading ignoring case.
  Preserve the card and payment restrictions in `meta.conditions`, percentage,
  hours and exclusions as printed. No personal eligibility or applications.
- Cite Auckland Transport and its copyright, the page URL, AT's last update
  date and UTC retrieval time. Prices are NZD. Local time is Pacific/Auckland.
  Give the matched and listed section counts and disclose skipped sections
  and warnings. A partial response cannot establish the complete rules.
  No match covers only verified headings. No live account or balance data.

The [AT platform terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit use to personal and domestic service enquiries and authorised business
with AT. The [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement)
allows a single personal, non-commercial copy. Acknowledge Auckland Transport
and its copyright. Reproduce information accurately and avoid misleading or
derogatory use. Marks require permission. See [source notes](references/source-notes.md).
