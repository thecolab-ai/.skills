---
name: au-harris-scarfe
description: "Search Australian Harris Scarfe department store listings for full, sale and HS Friends prices in AUD. First page only, including ranges. No checkout, stock, colour or size guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Harris Scarfe"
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
  thecolab.source_url: "https://www.harrisscarfe.com.au/en-au/"
  thecolab.allowed_domains: "www.harrisscarfe.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Harris Scarfe search prices

Use product keywords to read the first search page. Accents and quotes are stripped and typographic dashes become spaces before searching. Report the phrase in `scope` if it changed. Use `--literal` to keep the original spelling and punctuation. This can change which products appear on page one. A brand name alone
can redirect to a category instead, which this skill rejects.

```bash
python3 scripts/cli.py socks
python3 scripts/cli.py "work socks" --json
python3 scripts/cli.py "men's work socks" --literal --json
```

Include the title, link, retrieval time in UTC and the price labels in AUD.
The site can return unrelated products. It provides no listing timestamps
or offer end dates here. Prices can vary by size or colour. Keep both ends
of a price range. Avoid inferring stock, discounts or checkout totals.

- `online_only_label` records whether the card shows ONLINE ONLY. Its absence cannot confirm in-store availability.
- `full_aud` gives the displayed full or regular price.
- `sale_aud` gives the visible sale price where present.
- `friends_aud` requires HS Friends membership. Keep it separate from
  general prices. Null means that label was absent.

JSON contains `meta` and `results`. Report `returned` out of `total` and
the page count. Only page one is available. If `paging_complete` is false,
narrow the search before drawing conclusions. Invalid queries and redirects exit 2, access restrictions 4, network failures 5 and
unverified results 6.

[Website terms](https://www.harrisscarfe.com.au/en-au/terms-and-conditions)
limit use to personal, non-commercial purposes.
[robots.txt](https://www.harrisscarfe.com.au/robots.txt) disallows automated
access to `/search`. The Australian search form uses `/en-au/search/`.
Check that your use is allowed. See [source notes](references/source-notes.md).

Report the count, positions and available names or codes of skipped cards on a partial page. The source total includes those cards.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.
