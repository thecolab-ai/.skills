---
name: au-psw-school-uniforms
description: "Find Australian schools in PSW and check school uniform items and AUD price ranges on a school listing. No stock, sizing advice or required uniform rules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "PSW"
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
  thecolab.source_url: "https://psw.com.au/collections"
  thecolab.allowed_domains: "psw.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# PSW school uniform prices

Find the Australian school by part of its name or handle, then use its exact
handle. Keep schools with similar names separate.

```bash
python3 scripts/cli.py find Vermont
python3 scripts/cli.py uniforms vermont-primary-school --json
python3 scripts/cli.py uniforms vermont-primary-school --page 2
python3 scripts/cli.py uniforms wollert-secondary-college --json
```

- `find` searches the whole public PSW A–Z directory. `uniforms` returns
  one school catalogue page, up to 24 items. Read `meta.page`, `pages`,
  `returned` and `total`. If there are multiple pages, `partial` remains
  true even on the last one. Listings may change between calls.
- Report `min_aud` to `max_aud` as shown on the school card. Equal amounts
  mean one displayed price. Size prices can vary. Preserve the full product
  link including the school and variant. Generic pages can show different prices.
- Items listed may be optional, unavailable or preorder only. Do not infer
  requirements, size, availability, shipping, discounts or checkout cost.
  Give the source URL and UTC retrieval time from `meta`. No source update date.
- A school page that states no products succeeds with no results. This does
  not show that the school has no uniform. Invalid input or unknown school exits 2, access refusals 4, network
  failures 5 and inconsistent listings or pages 6. Start with page 1 to
  check the page count. See [source notes](references/source-notes.md).

PSW's [terms](https://psw.com.au/pages/privacy-policy) cover final sale and
custom gradwear orders. No open licence or commercial reuse grant identified.
Check permission before republishing.
