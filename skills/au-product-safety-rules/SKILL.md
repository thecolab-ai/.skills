---
name: au-product-safety-rules
description: "Search Australian consumer product bans and mandatory standards by product or injury hazard. Returns ACCC summaries and links, without assessing compliance or checking model recalls."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Australian Competition and Consumer Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.productsafety.gov.au/business/find-banned-products"
  thecolab.allowed_domains: "www.productsafety.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian product safety rules

Use the [ACCC bans list](https://www.productsafety.gov.au/business/find-banned-products) or
[mandatory standards list](https://www.productsafety.gov.au/business/search-mandatory-standards).
Run from this skill directory.

```bash
python3 scripts/cli.py bans --find magnets
python3 scripts/cli.py standards --find magnets --json
python3 scripts/cli.py standards --find "button batteries"
python3 scripts/cli.py standards --json
```

Choose one list per call. Omit `--find` for all pages in it. The optional fragment
matches titles, summaries or listed injury hazards locally, ignoring case,
accents, quotes and dash styles. A multiword search also matches titles
containing all the words in any order, including simple plurals. Include
the official link with each result. An empty hazards array means no label shown.
A subject may have both an overview and multiple separate standards.
Counts refer to pages. Model recalls and individual compliance are outside scope.

JSON includes `results` and `meta` with the listing URL, retrieval time in UTC,
matched and listed totals, paging and any skipped entries. The listings do not
supply issue or effective dates. Check the linked pages for scope and exclusions.
A missing match cannot establish safety or the absence of a rule. Report partial
results explicitly. Exit 2 means invalid input or no match, 4 blocked, 5 unavailable
and 6 unverified data.

Source: ACCC © Commonwealth of Australia. Based on ACCC data, extracted and
reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[ACCC copyright and disclaimer](https://www.productsafety.gov.au/about-us/using-our-website/disclaimer-and-copyright)
excludes the Coat of Arms, logos, third-party and otherwise marked material.

See `references/source-notes.md` for source checks. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for a live check.
