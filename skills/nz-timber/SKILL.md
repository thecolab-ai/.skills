---
name: nz-timber
description: "Search NZ Timber in New Zealand for decking, plywood, fencing and other building supplies by product name or dimensions. Read NZD card prices, sale, from, contact-for-price and sold-out labels. No confirmed yard stock, variant quotes, ordering or delivery costs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "NZ Timber"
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
  thecolab.source_url: "https://www.nztimber.net.nz/shop"
  thecolab.allowed_domains: "www.nztimber.net.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Timber prices

Search [NZ Timber shop cards](https://www.nztimber.net.nz/shop) for all
the supplied title terms in any order. Quote multiword searches. Dimensions
accept spaces, `x`, `×` or `by`. A search for `50x25` excludes `150x25`.
Use `structural plywood` or `non-structural plywood` to distinguish grades.

```bash
python3 skills/nz-timber/scripts/cli.py "(90x19) Premium" --json
python3 skills/nz-timber/scripts/cli.py "2400x1200x12MM" --json
python3 skills/nz-timber/scripts/cli.py Kwila --json
python3 skills/nz-timber/scripts/cli.py "90 × 45 SG8" --json
```

Omit `--json` for text. Report the full title with the NZD price and `basis`.
A pack can include a per-piece amount in its name. The price field belongs to
the listing. A “from” price has no specific size or pickup option confirmed.
`contact` means price unknown, including a zero placeholder. Sale and original
prices can coincide. A sold-out card can still show a price. All other
availability is unknown.

Only public cards are counted. `listed` counts them before filtering, `total`
counts verified matches. If partial, report the skipped count and identify
the cards by title and position. Cards are undated. Include UTC retrieval time and product
link. Check the shop notice for collection restrictions and confirm stock
with the yard, especially in West Auckland. No cart, quotes or orders.

[Terms of service](https://www.nztimber.net.nz/faqs) say NZD prices can change
without notice, delivery may be excluded, and supply depends on availability.
No open reuse licence identified. Attribute NZ Timber. See
[source notes](references/source-notes.md).
