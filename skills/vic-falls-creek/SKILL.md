---
name: vic-falls-creek
description: "Look up Falls Creek ski lift, terrain park and downhill run status labels, listed hours and run levels in Victoria, Australia. Returns the resort report with yearless update labels, without assuming live operation or safe access. Excludes snow depths and mountain biking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "sport"
  thecolab.source_owner: "Falls Creek Ski Lift Pty Ltd"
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
  thecolab.source_url: "https://www.skifalls.com.au/discover-falls-creek/conditions-maps/lifts-terrain"
  thecolab.allowed_domains: "www.skifalls.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Falls Creek lifts, terrain parks and runs

Use one command from this folder. Choose lifts, parks or runs, and
optionally match part of a name ignoring case. Leave at least five
seconds between requests per [robots.txt](https://www.skifalls.com.au/robots.txt).

~~~bash
python3 scripts/cli.py lifts --name Eagle
python3 scripts/cli.py runs --name "Wombats Ramble" --json
python3 scripts/cli.py parks
~~~

- Cite the [resort report](https://www.skifalls.com.au/discover-falls-creek/conditions-maps/lifts-terrain),
  section heading, exact Last Update label (latest_data) and UTC retrieval
  time. Use local Australia/Melbourne time (AEST or AEDT). The report
  omits the year, so freshness is unknown even on a matching weekday.
- Quote the reported status alongside each name, run level where shown
  and listed lift hours if available. The lift heading can describe
  expected operation. Hours can appear beside a closed lift. These are
  report labels only. No inference about operation now, access, safety,
  snowmaking, grooming, cross-country tracks or summer bike trails.
- Report matched and total counts for the selected section of this single
  page. Include partial warnings and any skipped rows. Hidden tables and
  repeated names within a group are withheld. Invalid inputs
  or no match exit 2 (6 when skipped rows or missing levels could match), missing time zone data 3, refusal 4, network failure
  5 and changed or inconclusive results 6.

© Falls Creek Ski Lift Pty Ltd. The resort's [terms](https://www.skifalls.com.au/terms-and-conditions)
link to lift, lesson, rental and pass conditions and privacy and conduct
policies. No open licence or commercial reuse grant identified. Check
permission for reuse. See [source notes](references/source-notes.md).
