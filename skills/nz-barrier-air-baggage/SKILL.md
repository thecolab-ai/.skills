---
name: nz-barrier-air-baggage
description: "Look up New Zealand Barrier Air cabin and checked bag allowances and excess rates for Great Barrier Island, North Shore, Whitianga, Tauranga, Kaitaia and Kerikeri flights, plus bike and surfboard charges and fishing rod restrictions. Published terms only, no quotes, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,waikato,northland,bay-of-plenty"
  thecolab.category: "transport"
  thecolab.source_owner: "Barrier Air"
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
  thecolab.source_url: "https://www.barrierair.co.nz/legal/terms-conditions/"
  thecolab.allowed_domains: "www.barrierair.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Barrier Air baggage

Read [Barrier Air’s published terms](https://www.barrierair.co.nz/legal/terms-conditions/)
for standard passenger baggage or sports equipment. Run from this directory.

```sh
python3 scripts/cli.py bags --json
python3 scripts/cli.py bags "Great Barrier Island"
python3 scripts/cli.py bags Kerikeri --json
python3 scripts/cli.py equipment bike --json
python3 scripts/cli.py equipment surfboard
python3 scripts/cli.py equipment "fishing rods" --json
```

- `bags` returns the two flight groups. Filter by one exact label ignoring
  case (Great Barrier Island, North Shore, Whitianga, Tauranga, Kaitaia or
  Kerikeri). A match returns the entire group. The terms do not distinguish
  the direction of travel. Do not infer a rate for an unlisted flight.
- Read the Premium and Economy checked allowance, carry-on weight, Seat Only
  rule and free-infant exception together. Weights are in kg. Discretionary
  rates are NZD per kg. The printed threshold includes the allowance boundary
  and may be ambiguous. No excess charge is calculated.
- `equipment` returns all items or one of `bike`, `surfboard` and
  `fishing rod`. Plurals are accepted. Prices are NZD per item one way.
  A null price means the charge is unknown. Include the heading and terms with each price,
  including limits, advance contact and conditions of carriage.

JSON includes `results` and `meta` with matched and listed totals, paging,
source, update month, UTC retrieval time and warnings. Quote the month
and warnings. Report `skipped_count` and `skipped` if partial. Terms may be stale.
Carriage, individual bookings, special fares and dangerous goods are outside scope.

© Barrier Air. The terms describe discretionary charges and space limits.
No open reuse licence found. Reference use only. For named training crawlers,
[robots.txt](https://www.barrierair.co.nz/robots.txt) disallows automated
access to this path. Check that your use is allowed. The default group
allows this page and signals no AI training.

See [source notes](references/source-notes.md) for parsing and errors.
