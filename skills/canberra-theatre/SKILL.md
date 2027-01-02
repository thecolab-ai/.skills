---
name: canberra-theatre
description: "Find shows at Canberra Theatre Centre in Australia by title, category or month. Returns advertised dates, booking labels, official show links and, when verified, venue and advertised time. No ticket prices or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Canberra Theatre Centre"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://canberratheatrecentre.com.au/whats-on/"
  thecolab.allowed_domains: "canberratheatrecentre.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra Theatre Centre shows

Run from the skill folder. No filters lists all shows once. Match part of the
title or an exact category ignoring case. A month selects advertised runs
overlapping that month, including cross-month runs.

~~~bash
python3 scripts/cli.py --month 2027-01
python3 scripts/cli.py --category Dance --json
python3 scripts/cli.py "Cameron James" --json
~~~

Give the title, printed date range in Canberra local time (Australia/Sydney,
AEST or AEDT), all listed categories, button wording and show URL. Keep
cancellations and exhausted allocations. A Buy button gives no evidence of
available seats. For a unique title match or missing dates or categories,
the skill checks up to four official show pages. Cite the linked page for
venue, advertised time and any dates or categories supplied via
`date_source_url` or `category_source_url`. Keep cancellation wording
with the advertised time. Dates can still be blank. Do not infer daily
performances, full session schedules, prices or live availability.

Include the [listing URL](https://canberratheatrecentre.com.au/whats-on/),
UTC retrieval time and count returned out of all readable shows. The listing
has no update date. Report partial results with skipped count and
labels, including otherwise matching shows with an unknown date or category
needed for a filter. No match or invalid input exits 2. Unverifiable
or inconclusive listings exit 6. Report the warning if all dated shows have ended.

The Centre's [terms](https://canberratheatrecentre.com.au/terms-and-conditions/)
(45–47) limit use to personal, non-commercial purposes without written
permission. Adaptation, distribution, publication, derivative works and
commercial use require written permission. See the [copyright notice](https://canberratheatrecentre.com.au/copyright/)
and [source notes](references/source-notes.md).

Empty category lists cannot confirm an empty calendar and exit 6. A filter miss on a populated list exits 2.
