---
name: nz-airport-visitor-arrivals
description: "Official Stats NZ counts of overseas visitors arriving through each New Zealand international airport (Auckland, Christchurch, Queenstown, Wellington, Hamilton, Dunedin) and by sea, for a month and for the year to that month, with the change on a year earlier. Use for questions like 'how many overseas visitors came through Queenstown Airport last month', 'are Hamilton's Australian flights bringing more tourists' or 'Dunedin international arrivals this year'. Can be narrowed to visitors living in one country, such as Australia, China or the United States. Not for total or domestic passengers, New Zealanders returning home, airline seats, flight times or live arrivals (use nz-airports), or hotel guest nights (use nz-tourism-data)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/information-releases/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Overseas visitors by New Zealand airport

Run from this folder. With no airport it lists every published port.

```bash
python3 scripts/cli.py visitors
python3 scripts/cli.py visitors Hamilton Dunedin ZQN --json
python3 scripts/cli.py visitors Queenstown --from Australia
python3 scripts/cli.py visitors Wellington --month 2025-10
python3 scripts/cli.py releases --json
```

The latest month takes about 25 seconds: three requests, with the 10-second pause that the site's robots.txt asks for.

## Reading the answer

- `month` is the calendar month and `year_ended` the 12 months to it. Say which one you quote. `by_year` gives the same period in the five published years.
- Counts are overseas residents staying under 12 months, at the port where Customs processed them. They are not all passengers.
- `null` for `month` or `year_ended` means no figure was available. Check `meta.skipped` for unreadable figures. It lists a port only from about 500 arrivals. Never report it as zero. A published 0 is a real zero.
- `--from` takes the places in the workbook: large source countries, some Australian states and Chinese regions. An unknown place or airport is an error that lists the valid ones.
- A month appears about six weeks after it ends. `meta.latest_data` is the month covered and `meta.released` the release date. Figures are those of that release and can be revised later.
- If `meta.partial` is true, name what is in `meta.skipped`.

Quote the workbook link in `meta.source_url` and credit Stats NZ ([CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/)).

Exit codes: 2 bad input or no such release, 4 blocked, 5 source down, 6 the page or workbook changed. Details are in [source notes](references/source-notes.md).
