---
name: nsw-vehicle-ferries
description: "Read NSW Government vehicle ferry fares, operating hours, scheduled interruptions, crossing times and vehicle capacity notes for New South Wales, Australia, including the Murray and Hawkesbury. Excludes real-time running status and waits."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "NSW Government"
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
  thecolab.source_url: "https://www.nsw.gov.au/driving-boating-and-transport/plan-your-trip/planning-tools-and-information/vehicle-ferries"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW vehicle ferries

Read the [NSW Government vehicle ferry directory](https://www.nsw.gov.au/driving-boating-and-transport/plan-your-trip/planning-tools-and-information/vehicle-ferries). This covers the nine crossings on that page. Other local or private ferries may be absent.

```bash
python3 skills/nsw-vehicle-ferries/scripts/cli.py --match Wymah
python3 skills/nsw-vehicle-ferries/scripts/cli.py --match Hawkesbury --json
python3 skills/nsw-vehicle-ferries/scripts/cli.py --match Putney --json
```

- Omit `--match` for all nine. A case-insensitive fragment searches the name and crossing description. An exact ferry name appears first. Other crossings may mention the same place in their directions. Include any skipped names and count. Give the matched and listed counts and each ferry name.
- Report the full schedule in local NSW time (Australia/Sydney including daylight saving). Keep banks, weekday and holiday distinctions, seasons, maintenance and daily closures together. Preserve unusual times exactly and flag ambiguity. For example, Sackville prints a comma in a maintenance time and Speewa lists breaks outside some shorter days.
- Keep trip minutes separate from wait times. Give the capacity in cars with any load, approach or vehicle notes as published. These figures cannot establish space available or vehicle suitability.
- Include the source, page modification date and UTC retrieval time. Individual verification dates are unknown. Use the page overview for fares. Community update links identify published PDFs. The lookup does not read attachments or confirm live conditions. The page refers to [Live Traffic NSW](https://www.livetraffic.com/) for operating status.
- Unknown searches exit 2, missing zone data 3, blocked or unavailable source 4 or 5, unverifiable listing or a miss with skipped ferries 6. If the exact ferry name is among the skipped entries, the lookup exits 6 even if other directions mention that ferry. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [Copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain notices and check exceptions including third-party content and government marks. Entries are selected and reformatted, with durations expressed as integer minutes.
