---
name: adelaide-metro-fares
description: "Look up Adelaide Metro regular, concession and student fares and passes in South Australia, including peak and off-peak prices, fare periods and card fee notes. No fare calculation, eligibility decisions or regional operator prices."
license: MIT
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.adelaidemetro.com.au/fares-and-passes/adelaide-metro-fares"
  thecolab.allowed_domains: "www.adelaidemetro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Metro fares

[robots.txt](https://www.adelaidemetro.com.au/robots.txt) disallows automated access to this path.
Check that your use is allowed before running the commands.

Use Python 3.10+ with time zone data and the repository library from the skill folder.

```bash
python3 scripts/cli.py --group regular --product Singletrip
python3 scripts/cli.py --group student --json
python3 scripts/cli.py --group concession --product Seniors --json
```

- Omit both filters to read all regular, concession and student fares.
  The optional product filter matches part of the printed name, ignoring
  case. Include every match with its product and passenger group.
- Report partial tables with `skipped_count` and the product names in
  `skipped`. The total includes unreadable prices across all groups.
  When only skipped fares match, the price is unknown (exit 6).
- Report AUD, source, UTC retrieval time and page modification date.
  `latest_data` is the page timestamp. The price effective date is
  unknown. Flag old pages and leave current validity unconfirmed.
- `both_periods` is the single cell spanning peak and off-peak. Otherwise
  use both price fields. Keep “FREE” as printed and include each starred
  product's possible card fee. Never equate Buy & Go with similarly
  named products or treat a null field as a zero price.
- Quote the relevant published travel periods in Adelaide local time
  (ACST or ACDT). Leave unresolved boundaries such as the weekday
  9:00 am gap in the October 2026 wording open. No fare calculations,
  eligibility decisions, regional prices, sales or travel recommendations.
- The site can refuse cloud connections. Try a home connection if blocked.
  Stop on rate limits.

Credit Adelaide Metro – Department for Infrastructure and Transport, South Australia.
The [copyright page](https://www.adelaidemetro.com.au/copyright-and-privacy)
states [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/),
excluding the piping shrike emblem, images and trademarked material.
Third-party rights may apply. The CLI and trimmed fixture select and reformat
[the tables](https://www.adelaidemetro.com.au/fares-and-passes/adelaide-metro-fares). See [source notes](references/source-notes.md).
