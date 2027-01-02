---
name: gold-coast-small-hire
description: "Find published garden equipment and lawn tool hire prices at Small Hire, Ashmore, Gold Coast, Queensland, Australia. Read four-hour, 24-hour, weekend and weekly rates with GST and surcharge notes. No availability checks, quotes or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Small Hire Gold Coast"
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
  thecolab.source_url: "https://smallhire.com.au/product-category/garden-care/"
  thecolab.allowed_domains: "smallhire.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast Small Hire

List rates for one garden equipment category from
[Small Hire](https://smallhire.com.au/product-category/garden-care/) in
Ashmore, Queensland.

```bash
python3 skills/gold-coast-small-hire/scripts/cli.py boring-trenching
python3 skills/gold-coast-small-hire/scripts/cli.py lawn-care --json
python3 skills/gold-coast-small-hire/scripts/cli.py "Boring & Trenching" --product trencher --json
```

Other categories are `garden-tools`, `chippers-stump-grinders`, `clearing-cutting`
and `stihl-battery-range`. Categories overlap. The printed category names
also work. Use `--product` for a name fragment within one category.
Matching ignores case, accents, quotes and dash styles.

- Keep each product URL with the full `rates_text`. Amounts are in AUD.
  Keep the listed periods, GST wording, trailer charges and weekend exclusions
  together. POA means price on application. An unlisted period has no known rate.
- Cite the listing URL and retrieval time (UTC). No rate date is published.
  Rates can change and extra charges may apply. No quotes, availability,
  eligibility decisions, hire calculations or bookings.
- The first list page is checked against the parent category count.
  `returned` counts matches. `omitted` counts missing or unreadable cards
  across the category. When `complete` is false, report `omitted`,
  `skipped_count`, names in `skipped` and `paging_finished`.
  A product miss exits 2 on a complete listing or 6 if incomplete.
- Bad category exits 2, access block 4, network failure 5 and unreadable
  listing 6. Respect retry_after when supplied.

© Small Hire Gold Coast. No open data licence identified. The
[hire terms](https://smallhire.com.au/terms-conditions/) cover equipment hire
and charges including the damage waiver. See [source notes](references/source-notes.md).
