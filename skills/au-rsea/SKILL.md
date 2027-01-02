---
name: au-rsea
description: "Find RSEA Safety Australia hardware, PPE and workplace safety links by URL words, then check a product SKU, listed AUD price and advertised was price. No store availability or suitability advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "RSEA Safety"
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
  thecolab.source_url: "https://www.rsea.com.au/"
  thecolab.allowed_domains: "www.rsea.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# RSEA Safety Australia prices

Search the [sitemap](https://www.rsea.com.au/documents/sitemap.xml) under
hardware, ppe and workplace-safety. All words must occur as substrings in
the path, ignoring case, accents, quotes and trade mark symbols. A multiplication
sign matches x in dimensions. This excludes unclassified URLs and other departments.
The links may include categories or old listings. Use product with a returned
path or full URL to check the price. Each command reads one page.

```bash
python3 skills/au-rsea/scripts/cli.py search "cable ties" --json
python3 skills/au-rsea/scripts/cli.py product hardware/fixings/cable-ties-os-cable-ties-190x4-8mm-black-pk-100
python3 skills/au-rsea/scripts/cli.py product hardware/electrical/companion-brands-torch-30-lumen-comp0834 --json
python3 skills/au-rsea/scripts/cli.py product ppe/hearing-protection/earmuffs/blue-rapta-earmuff-headband-29db-class-5-em-5002
```

Report the title, SKU, brand when shown and listed AUD price including GST. Check meta.canonical_url
for redirects. When meta.price_scope is parent, quote the parent SKU's offer
only. A size-specific link can lead to this page. Prices for individual
variants and the full price range remain unknown.
Quote a Was amount only if shown. Neither discounts nor availability are
guaranteed. No store selection, stock check, variant selection, checkout,
bulk pricing, shipping, suitability assessment or safety advice.

JSON meta gives the source URL, UTC retrieval time, total returned and
for search the number of valid links checked in the three sections. Report any
`skipped_count` and `skipped_rows` in the search note. A miss with
unverified records exits 6. Single sitemap
or product, no paging. No source price date or sitemap update date. Product
results contain price_aud and was_aud (null when absent). The optional brand comes from the main
product logo and is null when unconfirmed. Exit 2 for invalid
inputs, no URL matches, product 404 or a page-not-found redirect. Exit 4
means blocked, 5 network failure, 6 changed
or inconsistent pages including links without a supported product offer.

[RSEA terms](https://www.rsea.com.au/termsandconditions) cover GST and
reserve intellectual property rights to RSEA or its licensors. Use must
respect those rights. No open licence identified.
See [source notes](references/source-notes.md).
