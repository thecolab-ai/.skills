---
name: au-elite-rv
description: "Check Elite RV’s Australian used motorhome and campervan asking prices, government charge wording, odometer kilometres, features and drivetrain by model, body type, dealer location or listing ID. No live stock guarantee, valuations or enquiries."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Elite RV"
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
  thecolab.source_url: "https://www.auto-trail.com.au/used-motorhomes/"
  thecolab.allowed_domains: "www.auto-trail.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Elite RV used motorhomes and campervans

Read [Elite RV's terms](https://www.auto-trail.com.au/terms-of-use/) first.
Personal lookup only. The site prohibits bulk copying. It permits sharing
links and printing or saving pages for personal use. Other uses require
permission. Share the original listing link.

Run from this directory with Python 3.10+ and network access.

```sh
python3 scripts/cli.py --model Otway --location Lynbrook --json
python3 scripts/cli.py --model Adria --json
python3 scripts/cli.py --location Melbourne --body-type campervan --json
```

Choose at least one filter. Use a case-insensitive model substring,
`--body-type` (campervan or motorhome), or `--id` with the numeric suffix of
a vehicle link. For `--location`, use the dealer suburb, suburb with state,
state code or showroom city (Melbourne for Lynbrook, Gold Coast for
Burleigh Heads). Filters combine. The JSON
result shows up to five matches in source order for a targeted lookup.
No bulk export, finance, dealer contact or booking.

Keep each Australian dollar asking price with its own `charge_terms` and
`badge`. “Exc. Gov. Charges” excludes government charges. “Drive Away” is
the dealer's label. Preserve “Under offer” where present. The lookup skips
cards that signal an offer without a matching badge. A missing badge leaves
availability unknown. Compare listings by ID even for identical models.
Year is model year and odometer distance is in kilometres. The optional
`features` text is the dealer's subtitle, which may repeat the year or distance.

The [used inventory](https://www.auto-trail.com.au/used-motorhomes/) is
undated. Give the UTC retrieval time and leave stock age, availability and
final price unknown. The source has a single page. Report its total,
matched count and returned count. Note `truncated` when more than five
match, and `partial` with skipped card positions and reasons if applicable.
An empty stock grid with a published zero succeeds.
Exit 2 indicates invalid input or no match in listed stock, 4 blocked, 5 unavailable and
6 unverified data or an inconclusive search. See [source notes](references/source-notes.md).
