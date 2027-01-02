---
name: au-haymes-paint
description: "Find Haymes Paint shops and stockists in Australia by suburb or business name in store links. Look up addresses, services, Click and Collect labels and listed weekday hours. No live stock or dated holiday calendar."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Haymes Paint"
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
  thecolab.source_url: "https://www.haymespaint.com.au/pages/find-a-store"
  thecolab.allowed_domains: "www.haymespaint.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Haymes Paint stores and stockists

Search the [Haymes directory](https://www.haymespaint.com.au/pages/find-a-store)
by words in the store link. Try part of a suburb or business name. Copy
the returned slug to look up that specific shop or independent stockist.

```bash
python3 skills/au-haymes-paint/scripts/cli.py search Ballarat --json
python3 skills/au-haymes-paint/scripts/cli.py hours haymes-paint-shop-ballarat-ballarat-central
python3 skills/au-haymes-paint/scripts/cli.py hours earls-hardware-st-kilda --json
```

Search returns all matching links in the published directory sitemap,
with link modification dates and offsets when known. These may be stale.
Report partial results. The directory counts verified links. Skipped
entries (including all copies of duplicate links) and unknown dates are
identified by one-based positions in the full sitemap. No postcode,
distance, address or full trading name search. The hours command reads
one page. Report its shop name, address, tags, Click & Collect flag and
seven weekday labels. Blank hours mean unknown (JSON null, complete
false). Keep holiday annotations and shortened time ranges as printed. Times are local to
the shop. No dates are given for these hours. Never infer opening on a
specific date, stock or pickup eligibility.

JSON meta includes source, UTC retrieval time, returned total, paging
completion and null listing date. Search also counts store links.
Exit 2 covers invalid or unmatched queries, 4 blocked or limited access,
5 network failure and 6 changed or incomplete responses.

© Haymes Paint. Its [terms of service](https://www.haymespaint.com.au/policies/terms-of-service)
refer to the [terms of sale](https://www.haymespaint.com.au/pages/terms-and-conditions-of-sale).
They restrict use of names and logos associated with goods to authorised
uses. No open licence stated. See [source notes](references/source-notes.md).
