---
name: wa-kidsport-clubs
description: "Find Western Australian clubs listed as approved for KidSport vouchers by club name. Returns sports, season and listed locality. No membership availability, fees, voucher applications or eligibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Department of Creative Industries, Tourism and Sport, Government of Western Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://kidsport.dlgsc.wa.gov.au/find-a-club/"
  thecolab.allowed_domains: "kidsport.dlgsc.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA KidSport approved clubs

Search by a plain club name fragment in the [WA KidSport finder](https://kidsport.dlgsc.wa.gov.au/find-a-club/).
A keyword can match a registered name which differs from the displayed preferred
name. A place or sport in a name is a keyword search. No geographic or sport filter.

```sh
python3 scripts/cli.py Albany
python3 scripts/cli.py Perth --page 2 --json
```

- Give the source, UTC retrieval time, displayed name, approval label, sports,
  season and listed locality. Blank labels are unknown. The source supplies no
  update date and can be stale. Confirm participation and activity sites with
  the program. No contact details, eligibility checks or applications.
- Each request reads one page of up to 50. Report page, returned count and
  source total. Follow `next_page` until null for all matches. The last page
  sets `paging_complete` even if you started in the middle. Results can change
  between pages. Include skipped positions and reasons if partial.
- A verified search with no name match exits 0 with empty results. Try a
  shorter name without punctuation. Exit 2 indicates bad input or a page
  beyond the search. Exit 4 means blocked, 5 unavailable and 6
  changed response, inconsistent or capped counts, or no verified rows.

## Reuse

Credit the Department of Creative Industries, Tourism and Sport, Government of
Western Australia. [Copyright](https://www.cits.wa.gov.au/department/copyright)
restricts commercial reproduction and reuse without prior written permission
unless an exception or different terms apply. Third-party rights can apply.
[Source notes](references/source-notes.md).
