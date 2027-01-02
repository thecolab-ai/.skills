---
name: northland-fullers-tours
description: "Check Fullers Bay of Islands cruise and tour prices in Northland, New Zealand, including Cape Reinga, Kā Uri, Russell, Hole in the Rock, Day in the Bay and R Tucker Thompson. Get child and family conditions, departure wording, duration and fare inclusions. No live sailings or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Fullers Bay of Islands"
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
  thecolab.source_url: "https://www.dolphincruises.co.nz/bay-of-islands-cruises/"
  thecolab.allowed_domains: "www.dolphincruises.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fullers Bay of Islands fares and departure panels

Read the operator's [cruises](https://www.dolphincruises.co.nz/bay-of-islands-cruises/)
and [tours](https://www.dolphincruises.co.nz/bay-of-islands-tours/).
Run from this directory.

```sh
python3 scripts/cli.py ka-uri --json
python3 scripts/cli.py "Cream Trip" --json
python3 scripts/cli.py cape-reinga
python3 scripts/cli.py day-in-the-bay --json
python3 scripts/cli.py hole-in-the-rock
```

Also choose `russell` for the mini tour or `day-sail` and `sundowner` for
R Tucker Thompson. Quoted names such as `"Kā Uri"`, `"Russell Mini Tour"` and
`"Original Cream Trip"` work too. You can also use the current product page
titles, including `"R Tucker Day Sail"` and `"Cape Reinga and Ninety Mile Beach"`.
Excludes combo deals, extras and scheduled ferry routes.

- Give the option name, pickup, seasonal departure wording, times, duration
  and fine print together. Times use Pacific/Auckland. Keep printed date
  ranges intact. They may have expired. Never infer departures on unlisted
  dates, especially holidays. No live sailings or reservations.
- Quote NZD fares with their passenger conditions. Keep any headline
  “From” qualifier. The cheapest headline can belong to a different
  pickup. Kā Uri publishes more restrictive child ages than the general
  rules. Flag that difference and confirm with Fullers before relying on
  either. No eligibility decisions or price calculations.
- Use `meta.fare_faqs` for selected product questions about pickup,
  season, age restrictions and inclusions. Keep each answer with its
  question. Missing details are unknown. Report any `skipped_faqs`
  separately from skipped fare options.
- Include both URLs, UTC retrieval time, warnings and any named skips.
  `total` counts options on this product page, `returned` counts verified
  ones. If `partial`, treat skipped options as unknown. No update date
  supplied. See [source notes](references/source-notes.md).

[Operator terms](https://www.dolphincruises.co.nz/terms/) state NZD prices
include 15% GST and can change without notice. Departures depend on minimum
numbers, sea and weather conditions. © Explore Group. No open licence found.
Credit Fullers and check permission before reuse. MIT covers the code.
