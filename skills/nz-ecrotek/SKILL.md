---
name: nz-ecrotek
description: "Check Ecrotek New Zealand beekeeping supplies by category. Find listed dollar prices before GST and special order or availability enquiry labels for hive frames, tools and protective gear. No stock counts, variant quotes or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Ecrotek Limited"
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
  thecolab.source_url: "https://www.ecrotek.co.nz/products/hiveware-frames"
  thecolab.allowed_domains: "www.ecrotek.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ecrotek beekeeping supplies

Read [Ecrotek NZ](https://www.ecrotek.co.nz/products/hiveware-frames) category links
and product listings. Use the category slug, since several categories have the
same visible name. Featured links include `new`, `hot-deals` and `super-savings`.

```bash
python3 scripts/cli.py categories --query frames
python3 scripts/cli.py products new --json
python3 scripts/cli.py products hiveware-frames --page 2 --query BioForme --json
python3 scripts/cli.py products beekeeping-equipment --query "hive tool"
python3 scripts/cli.py products hiveware-frames-plastic --query HoneyMax --json
```

- Each call reads one page. Products default to page 1. Follow `next_page` until
  it is null for a full category. Report page and match counts. Multi-page
  results stay partial even on the last page. Total product count is unknown
  across pages. Items can move while browsing.
- Optional queries match part of the title or slug for categories and title
  or master SKU for products. Matching ignores case, macrons, quotes and dash
  styles. An explicit empty category on page 1 succeeds. A local filter miss
  exits 2. On a partial parse a miss exits 6, as does an empty later page.
- Report `skipped_count` and `skipped` for damaged links or product cards.
  Page counts include skipped cards. `returned` counts usable matches.
- Keep listings with distinct master SKUs separate even if they share a product URL.
- Preserve the dollar amount and **+GST**. NZD is assumed from the NZ store.
  Quote the complete title and enquiry note together. Pack basis beyond the
  title, other sizes, variant prices, dispatch and actual stock are unknown.
  Never infer availability from an Add to cart label.
- Prices are undated. Cite the page, product URL and UTC retrieval time.
  No orders, enquiries, accounts or cart actions.

© Ecrotek. Its [terms of sale](https://www.ecrotek.co.nz/terms) state specials
apply online while stocks last and offers can change. No open licence or
commercial reuse permission identified. Credit Ecrotek and check before reuse.
See [source notes](references/source-notes.md).
