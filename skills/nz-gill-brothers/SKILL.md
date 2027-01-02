---
name: nz-gill-brothers
description: "Check Gill Brothers Farm Produce online fruit and vegetable prices in NZD, sale prices, selling units and listed stock in Lincoln, Canterbury, New Zealand. Reports unclear units explicitly. No delivery fees, checkout or confirmed shop inventory."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "lincoln"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Gill Brothers Farm Produce"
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
  thecolab.source_url: "https://gillbrothers.co.nz/"
  thecolab.allowed_domains: "gillbrothers.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gill Brothers Farm Produce prices

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py bananas --stock in
python3 scripts/cli.py "Red Capsicum"
python3 scripts/cli.py --sale --json
python3 scripts/cli.py "NZ Green kiwi" --stock out --json
```

Search by a substring of the product title or its homepage description.
Matching ignores case, accents, quotes and dash styles. A description can
identify the produce even when the title only names a variety. Omit
filters for all homepage rows. `--sale` selects explicit markdowns
with an original price. It excludes deals only mentioned in titles.
`--stock in` or `--stock out` uses the row's online stock flag. No
matches is an error. For JSON, `listed` counts homepage table rows
and `total` counts matches.

Report NZD per listed offer, including the product name and unit.
Keep `issues` with each row. When the title, price or total conflict,
`price_nzd` is null. When a selling unit is missing or unclear, `unit`
is null. Preserve `price_text` and `total_text` for context. Never
infer a unit or convert the price. `previous_nzd` is present only for
a marked sale and null otherwise.

The table has no effective date. Retrieval time is UTC. Stock and
prices may change. The lookup excludes other catalogue pages, delivery,
checkout and physical store availability.

Credit [Gill Brothers Farm Produce](https://gillbrothers.co.nz/).
The site reserves all rights. Its [privacy policy](https://gillbrothers.co.nz/privacy-policy/)
and [refund policy](https://gillbrothers.co.nz/return-refund-policy/)
do not grant catalogue reuse rights. MIT covers the code.
See [source notes](references/source-notes.md).

Report `partial`, `skipped_count` and `skipped` for unverified listings.
`listed` includes them. A complete table with matching zero totals exits 0. A partial table without a verified
match exits 6. Stock is unknown. A weight in the title alongside a per-kg
price leaves the selling unit unclear. Quote both labels.
