---
name: nz-gvi-electric
description: "Search GVI Electric’s New Zealand vehicle listings by keyword, dealer fuel label, sale or arriving badge. Returns advertised NZ dollar prices, savings, on-road cost wording, kilometres, vehicle specifications and listing links. No range estimates, finance, battery checks or stock confirmation."
license: MIT
metadata:
  thecolab.category: "shopping"
  thecolab.source_owner: "GVI Electric"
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
  thecolab.source_url: "https://www.gvielectric.kiwi/vehicles"
  thecolab.allowed_domains: "www.gvielectric.kiwi"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# GVI Electric vehicle listings

Use Python 3.10+ and network access from the skill folder.

```bash
python3 scripts/cli.py --query Leaf --json
python3 scripts/cli.py --fuel hybrid --sale
python3 scripts/cli.py --arriving
```

- Search the full visible heading, ignoring case. The short photo title
  may omit trim details. Treat promotional claims in the heading as dealer
  wording. Omit `--query` to
  include all titles. Add `--sale` for vehicles with both a special price
  and an on-sale badge. The catalogue also includes hybrids and two-wheelers.
- Use `--fuel electric` or `--fuel hybrid` for the specification label.
  Quote it as listed, even if the heading describes a different technology.
  Use `--arriving` for that badge. Filters combine. The dealer's
  `saving_display` is separate from the advertised cash price.
- Quote the NZ dollar price together with the on-road cost label. “+ ORC”
  means on-road costs are extra. Include kilometres, dealer specifications,
  any badges, the listing link and UTC retrieval time. The year in the
  title describes the vehicle. Listings have no published refresh date.
  Availability, battery condition and range are unverified.
- Report `total`, `matched`, `returned` and any skipped cards. The script
  reads up to 20 pages before filtering. The output limit defaults to
  20 and accepts 1–500. Check `truncated` before calling the answer complete.
  Listings can change between requests. See [source notes](references/source-notes.md).

[Genuine Vehicle Imports Electric](https://www.gvielectric.kiwi/vehicles)
displays a copyright notice. No separate site use terms or open licence
were found on the catalogue. Link to the dealer and check permission before reuse.

Only the explicit no-results panel on page one can confirm an empty catalogue. A zero range alone, conflicting rows or a missing later page exits 6.
