---
name: au-stihl-service-kits
description: "Look up numbered STIHL service kits in Australia by kit number, including the published part number, AUD price and machine-number notes for chainsaws, blowers and other equipment. No fit verdict, stock or maintenance advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "STIHL Australia"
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
  thecolab.source_url: "https://www.stihl.com.au/sitemap.xml"
  thecolab.allowed_domains: "www.stihl.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# STIHL Australia service kits

List numbered service kit links in the [Australian sitemap](https://www.stihl.com.au/sitemap.xml).
Supply a kit number for its product page. A kit number differs from
the longer part number.

```bash
python3 skills/au-stihl-service-kits/scripts/cli.py
python3 skills/au-stihl-service-kits/scripts/cli.py 7
python3 skills/au-stihl-service-kits/scripts/cli.py 37 --json
```

- Report the part number, both titles if different, AUD price including
  GST and any asterisk. Preserve machine-number text and comparison
  signs exactly. Missing notes are unknown. Never infer compatibility,
  serial ranges or what an unexplained asterisk means.
- Prices come from the structured offer and matching static markup.
  The price container uses an invisible class. What a browser or local
  dealer shows may differ. No stock, sale dates, labour or order lookup.
- Coverage is limited to numbered service kit URLs in this sitemap.
  Dealer-only parts and other kits may be absent. Report the verified
  link count, any partial flag and skipped one-based sitemap positions.
  There is one sitemap and no product pagination.
- Cite product or sitemap URL and UTC retrieval time. Sitemap dates are
  link modification dates. No price timestamp is published.
  Exit 2 covers invalid or unmatched numbers, 4 blocked or limited access,
  5 network failure and 6 changed or unverifiable data.

© STIHL. All rights reserved. The [legal information page](https://www.stihl.com.au/en/legal/legal-info)
links privacy, cookie, warranty, disposal and promotional conditions.
No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).

The robots.txt rules exclude cart and login paths. This lookup reads the sitemap and public product pages.
