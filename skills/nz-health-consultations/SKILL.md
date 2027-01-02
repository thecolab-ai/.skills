---
name: nz-health-consultations
description: "Search open, forthcoming and archived New Zealand Ministry of Health and Ministerial committee consultations by topic. Get Health Consultation Hub summaries, links, listing dates and a selected consultation’s published opening and closing dates. No survey responses, submissions or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "New Zealand Ministry of Health"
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
  thecolab.source_url: "https://consult.health.govt.nz/consultation_finder/"
  thecolab.allowed_domains: "consult.health.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Health Consultation Hub

Run from the skill folder. No authentication required. Leave five seconds
between calls to respect the site's crawl delay.

```bash
python3 scripts/cli.py --status open
python3 scripts/cli.py --status forthcoming
python3 scripts/cli.py --status closed --keyword "natural health products" --detail regulatory-policy/natural-health-products --json
python3 scripts/cli.py --page 3
```

Use the Ministry of Health [finder](https://consult.health.govt.nz/consultation_finder/)
for Ministry and Ministerial committee activities on this portal. Omit
status to include all listed states. The optional keyword searches
titles or descriptions on the site. A confirmed empty finder page succeeds. A missing ID on a populated page is an error.

Read one page of up to 30 notices, starting at page 1. Follow the
reported page count. Results can move between requests. To verify both
dates, repeat the same query and page with --detail and the exact ID
from that page. This adds a five-second pause and one public notice GET.
JSON listing_total and paging_complete refer to the search before
selecting a notice. Only single-page searches are complete in one call.
Report any skipped notices by name and count. A partial page cannot
confirm an ID is absent. The finder `summary` can be shortened by the Hub.

Keep the state and date label together. Opened gives an opening date.
A missing closing date is unknown. Use --detail to check the notice.
Dates are NZ calendar dates. Check the link for exact closing times.
JSON latest_data is the latest date returned, possibly a future close.
Retrieval is UTC. No revision date is given. Never fetch responses or
submit feedback.

The [terms of use](https://consult.health.govt.nz/terms_and_conditions/)
describe a Ministry service operated with Delib technology. No explicit
reuse licence was identified. Credit and link to the Ministry and check
permission before reuse. MIT covers code. See [source notes](references/source-notes.md).
