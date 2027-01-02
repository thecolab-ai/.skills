---
name: au-booktopia
description: "Check Australian Booktopia prices in AUD, book formats and availability for a specific ISBN-13 or print book page. Excludes delivery estimates, checkout and local store stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Booktopia Direct Pty Ltd"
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
  thecolab.source_url: "https://www.booktopia.com.au/"
  thecolab.allowed_domains: "www.booktopia.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Booktopia Australia

Look up one print edition from the skill folder. This site refuses most cloud
servers. Run it from a home connection. Allow at least 10 seconds between lookups.

```bash
python3 scripts/cli.py 9780733344756 --json
python3 scripts/cli.py https://www.booktopia.com.au/the-german-ward-pip-williams/book/9781923135444.html
```

- Supply an ISBN-13 or an Australian Booktopia print book URL. Only the number
  is used. No title search, digital editions, checkout or delivery checks.
- Report edition, format, AUD price, availability label if given, page country,
  canonical link and UTC retrieval time. The site can serve an NZ page with
  prices still explicitly in AUD. No stock or price timestamp is published.
  The publication date belongs to the book. Future dates can indicate a preorder.
- Missing availability is unknown. A price alone cannot establish stock.
  A blocked page, ambiguous offer or unavailable edition gives a non-zero exit.
  See [source notes](references/source-notes.md) for checks and limitations.

[Terms of Business](https://www.booktopia.com.au/termsOfBusiness) list prices in
Australian dollars and limit purchases to personal or business use, with resale
requiring written agreement. Digital content is for personal use only.
No open licence for catalogue reuse was found. Fixtures keep a few factual fields
and substitute sample titles and URLs.

Run `scripts/test_contract.py` offline. `scripts/smoke_test.py` checks fixtures and
one live page.
