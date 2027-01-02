---
name: wellington-zoo
description: "Look up Wellington Zoo in New Zealand for general entry prices, family passes, Zoo Crew annual membership rates, concession notes, ordinary opening hours and daily animal talk times. Excludes booking, special events and live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Wellington Zoo"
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
  thecolab.source_url: "https://www.wellingtonzoo.com/visit/plan-your-day"
  thecolab.allowed_domains: "www.wellingtonzoo.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Zoo

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
Read the zoo's [Plan your day](https://www.wellingtonzoo.com/visit/plan-your-day)
page. Both commands include the ordinary hours in the banner. Allow at
least ten seconds between requests per [robots.txt](https://www.wellingtonzoo.com/robots.txt).

```bash
python3 scripts/cli.py prices --json
python3 scripts/cli.py prices --group membership
python3 scripts/cli.py talks --json
```

- Prices are NZD as displayed, including FREE. Use `--group entry` for general
  admission and family passes or `--group membership` for annual Zoo Crew rates.
  Keep Adult and International Adult separate. Include the visitor note about
  identification, concessions and caregivers. Do not infer eligibility or totals.
- Talks include the original time and a 24-hour time. All visitor hours are
  Pacific/Auckland local time, including daylight saving when applicable.
- Report the page link, UTC retrieval time, and unknown source date. Hours and
  talks may change. These listings cannot confirm opening on a specific date,
  last entry, availability, special events or bookings.
- JSON includes the total in the selected table or schedule and the number
  returned after filtering. Exit 2 means invalid input, 4 blocked or rate
  limited, 5 network failure and 6 changed or incomplete content.

© Wellington Zoo. [Terms and Conditions](https://www.wellingtonzoo.com/visit/conditions-of-entry)
restrict commercial activity at the zoo and commercial use of tickets.
No open licence for the website data was found. Return facts and a link.
See [source notes](references/source-notes.md).
