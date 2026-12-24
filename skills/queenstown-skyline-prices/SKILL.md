---
name: queenstown-skyline-prices
description: "Check Skyline Queenstown's advertised NZD adult, child and family package prices in New Zealand for the gondola, luge rides, Stratosfare dining and stargazing tours. No availability, age eligibility decisions, booking or final quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "Skyline Queenstown (Skyline Enterprises Limited)"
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
  thecolab.source_url: "https://queenstown.skyline.co.nz/pricing-and-packages/"
  thecolab.allowed_domains: "queenstown.skyline.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queenstown Skyline Prices

Read a [Skyline Queenstown price page](https://queenstown.skyline.co.nz/pricing-and-packages/)
from this folder. Choose `gondola`, `luge`, `dining` (Stratosfare) or
`stargazing`. Add `--json` to any lookup.

```bash
python3 scripts/cli.py gondola --find Upgrade
python3 scripts/cli.py luge --find "6 Luge Rides each" --json
python3 scripts/cli.py stargazing
```

Search locally with `--find` for a case-insensitive substring in the
package, note or price group. Use the original language, e.g. 普通话 for
Mandarin listings. Without a filter the selected page includes every
package card. Counts are per page. Packages can appear on multiple pages.

- Report the full package label, notes, NZD prices by printed group,
  page conditions, URL and UTC retrieval time. No price date is shown.
  Preserve the 3 Day upgrade requirement and the separate family prices.
  A family size alone does not establish eligible combinations.
- Keep the peak-holiday exclusion on unlimited luge, and the language and
  minimum age notes for stargazing. The Mandarin family note gives a
  start day and month without a year. No tour date is confirmed.
- No eligibility decisions, seat availability, booking or final quotes.
  Pricing age bands do not establish permission to ride. Separate
  [luge terms](https://queenstown.skyline.co.nz/terms-and-conditions/luge/)
  include height and age restrictions.

© Skyline Enterprises Limited. [Booking terms](https://queenstown.skyline.co.nz/terms-and-conditions/)
state prices are NZD including relevant taxes. No open licence found.
Check permission before reuse. See [source notes](references/source-notes.md).
