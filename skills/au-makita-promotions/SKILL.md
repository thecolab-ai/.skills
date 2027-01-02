---
name: au-makita-promotions
description: "Look up Makita Australia redemption promotions by exact tool or kit model number. Get promotion periods, final claim dates and official banner links. No eligibility decisions, bonus interpretation or claim submission."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Makita Australia"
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
  thecolab.source_url: "https://makita.com.au/promotions"
  thecolab.allowed_domains: "makita.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Makita Australia promotions

Look up one exact tool or kit model on the [Australian promotions page](https://makita.com.au/promotions).
Omit the model for all published cards.

```bash
python3 skills/au-makita-promotions/scripts/cli.py --model DLX2419T
python3 skills/au-makita-promotions/scripts/cli.py --model LM002GT203 --json
```

- A match returns the whole model group for its banner. Match model numbers
  without regard to case. Preserve suffixes. Totals count cards before and
  after filtering on a single page.
- Give the source URL, UTC retrieval time, promotion period and separate
  final claim date. Printed Australian dates are normalised to YYYY-MM-DD.
  Report latest_data as the Promotions article revision (UTC). It may predate
  the offers. Card refresh, cutoff times and time zone are unknown. Cards may
  be out of date. Do not infer eligibility or that a claim is still open.
- Link to the official banner and campaign for the bonus and its terms.
  The page says bonuses cannot be substituted. This lookup reads no
  artwork or claim forms and does not check invoices or submit claims.
- No exact match or invalid input exits 2. Intermittent access blocks
  exit 4, network failures 5 and unfamiliar or empty pages 6. Respect
  retry_after if supplied.

© Makita Australia. All rights reserved. No open licence identified.
[robots.txt](https://makita.com.au/robots.txt) disallows automated access
to this path for named crawlers including GPTBot and ClaudeBot. Check that
your use is allowed. See [source notes](references/source-notes.md).
