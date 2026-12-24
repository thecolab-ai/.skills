---
name: napier-cruise-ships
description: "Look up Napier, New Zealand cruise ships by vessel or date. Find Hawke’s Bay cruise passenger disembarkation ETAs, departures, berths, previous and next ports, listed passengers and crew. Published calls only, no freight, pilot arrivals or live positions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Napier Port"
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
  thecolab.source_url: "https://www.napierport.co.nz/quick-links/cruise-schedule/"
  thecolab.allowed_domains: "www.napierport.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Napier cruise ships

**© Napier Port. Informational, non-commercial use only.** Include prominent
acknowledgement of Napier Port's rights in any reproduction under its
[website terms](https://www.napierport.co.nz/port-of-napier-ltd-website-terms-of-use/).
The MIT licence covers the code.

Read the [cruise schedule](https://www.napierport.co.nz/quick-links/cruise-schedule/)
from the skill folder. For example, to see all published calls, a particular
day or a vessel, run one of these commands.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --date 2027-01-28
python3 scripts/cli.py --vessel "Viking Venus" --json
```

The optional filters combine. Use YYYY-MM-DD for the listed passenger ETA
date and any case-insensitive substring for a vessel. Examples depend on
the current schedule. A missing match in a published schedule gives exit 2,
or 6 when some rows could not be read.
A schedule that visibly says it has no data gives exit 0 and no results.
Neither establishes that no ship will visit.

Use `disembarkation_eta` for when passengers are expected to be ready to
disembark. Pilot station arrival is a different time. `etd` is the scheduled
departure. The site gives wall times without a zone. Report the assumption
of Napier local time (Pacific/Auckland). Passenger and crew counts are
listed figures only. Actual numbers ashore are unknown. Preserve “To be
notified” and missing values as unknown.

ETA years are inferred from departure, including overnight stays. Report
any skipped rows in `meta.note` when `meta.partial` is true.
The CLI reports the total published calls and the number returned.
The page gives no update timestamp or guaranteed schedule horizon.
Retain the source URL and retrieval time and note that calls may change.
See [source notes](references/source-notes.md) for parsing and error handling.
