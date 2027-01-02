---
name: au-cartridges-direct
description: "Search CartridgesDirect Australia for ink or toner by printer model or part number. Check listed AUD prices and printer model mentions on a cartridge page. Personal use only. No installation advice or live stock guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "CartridgesDirect"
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
  thecolab.source_url: "https://cartridgesdirect.com.au/"
  thecolab.allowed_domains: "cartridgesdirect.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# CartridgesDirect Australia

Use these commands for public keyword matches and individual cartridge
listings. Search may refuse cloud servers. Run from a home connection.
Wait at least 10 seconds between requests per robots.txt.

```bash
python3 skills/au-cartridges-direct/scripts/cli.py search HL-L2445DW
python3 skills/au-cartridges-direct/scripts/cli.py search TN2530 --page 2 --json
python3 skills/au-cartridges-direct/scripts/cli.py product brother-tn2530-toner-cartridge --printer HL-L2445DW --json
python3 skills/au-cartridges-direct/scripts/cli.py product brother-tn-2530-black-toner-cartridge-2-pack --printer HL-L2445DW
python3 skills/au-cartridges-direct/scripts/cli.py product compatible-brother-tn2530xl-toner-cartridge/ --printer HL-L2445DW --json
```

Search returns one page from the Products tab. It can include unrelated
matches and printers. Keep the product total, page and next_page. A null
next_page means the last page. For a cartridge pass a hyphenated product
handle exactly as returned, including capital letters and any final slash.
Report partial results with skipped positions and any readable titles.
Search cards include `price_aud` when the displayed tax-inclusive prices
agree. Null means missing or conflicting prices. Search terms and printer
codes accept typographic quotes, dash variants and accents.

Report product AUD price, manufacturer, type, size, colour, page yield
and Suitable Printers as labelled. The yield basis
can be unclear for packs. Quote both SKUs if Quick facts and Details
disagree. Some bundles only show the Quick facts SKU. Leave the Details
SKU unknown in that case. Optional `--printer` checks a literal model code
in Description and the Suitable Printers field separately. Report both
flags and warnings.
False means absent from that section. Null means missing data. Model lists
can contradict each other. A mention, even in both, cannot confirm fit.

Both commands support `--json`. Meta includes source URL and retrieval
time in UTC. No publication or price timestamp is supplied. Exit 2 means
bad input, pages past the end or no exact code mention, 4 blocked or rate limited,
5 network error and 6 changed or incomplete page.

[Store terms](https://cartridgesdirect.com.au/terms-and-conditions) describe
daily price updates and indicative stock. The [copyright policy](https://cartridgesdirect.com.au/copyright)
permits personal downloads only. No commercial exploitation or redistribution
without permission except where copyright law permits. See
[source notes](references/source-notes.md).
