---
name: nz-food-awards
description: "Search 2026 New Zealand Food Awards Supreme, Gold, Silver and Bronze recipients or list finalists by category, product or entrant. Historical 2026 edition only. Medal listings have no category field and do not show where to buy products."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "New Zealand Food Awards (Massey University)"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.foodawards.co.nz/2026"
  thecolab.allowed_domains: "www.foodawards.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Food Awards 2026

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --search "Taste of the Alps"
python3 scripts/cli.py --category "Lifetime Achievement" --json
python3 scripts/cli.py --award gold --search onion
```

Filter by `--award supreme|gold|silver|bronze|finalist`. Search part of an
entry or organisation with `--search`. Use `--category` for part of a
finalist category name. Text filters ignore case, accents, quote
and dash variants. You can omit ® from a name or search for the symbol
on its own. Use either “and” or “&” between words. Omit
filters for all listings. No matches or incompatible filters are errors.

Use `--json` for structured output. `entry` may be a product or a person.
`listed` counts all listings and `total` counts verified matches.
If `partial` is true, report `skipped_count` and the names in `skipped`.
A miss on a partial page exits 6. One entry can
appear multiple times. Only finalist listings show categories
and, where stated, a `category_sponsor`. Keep
them separate from the medal and Supreme results, whose category is
null. Report the 2026 edition year. No update date is given. Retrieval
time is UTC.

Credit [New Zealand Food Awards](https://www.foodawards.co.nz/2026).
The [competition terms](https://www.foodawards.co.nz/s/NZFA-2026-Terms-and-Conditions.pdf)
govern entry. Massey University's [disclaimer](https://www.foodawards.co.nz/disclaimer)
says information may change without notice. No public reuse licence
was identified. MIT covers the code. See [source notes](references/source-notes.md).
