---
name: nsw-fire-danger
description: "Look up NSW fire danger ratings and total fire bans by district or council in the NSW Rural Fire Service RSS snapshot for today and tomorrow. Excludes incident warnings, park bans and permit checks."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney zoneinfo and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Rural Fire Service"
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
  thecolab.source_url: "https://www.rfs.nsw.gov.au/feeds/fdrTobanRSS.xml"
  thecolab.allowed_domains: "www.rfs.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW fire danger ratings and total fire bans

Run from the skill folder. One request reads the [RFS district RSS feed](https://www.rfs.nsw.gov.au/feeds/fdrTobanRSS.xml).

```bash
python3 scripts/cli.py ratings
python3 scripts/cli.py ratings --district 'Greater Hunter'
python3 scripts/cli.py ratings --council Sydney --json
```

Omit filters to list all 21 districts, including the ACT entry as published
by NSW RFS. Use one exact, case-insensitive RFS district or council label.
Some council entries cover part of an area only, such as Northern parts of
Murrumbidgee. Unknown labels give an error. There is no address search.

Report the dated rating and total fire ban flag together with the publication
time, notice and attribution. Dates follow Australia/Sydney (AEST or AEDT).
`NONE` means no rating issued. The feed can be hours old. Tomorrow's entries
can be forecasts and the feed does not indicate finalisation. A "No" flag
only describes the snapshot. It cannot confirm permission to burn or rule
out local restrictions. Excludes park and solid fuel bans and fire incidents.
See the [RFS list and forecast notes](https://www.rfs.nsw.gov.au/fire-information/fdr-and-tobans).

## Source and reuse

[NSW RFS feed terms](https://www.rfs.nsw.gov.au/news-and-media/stay-up-to-date/feeds)
license RFS material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
subject to stated exceptions. RFS disclaims accuracy and reserves the right to
prevent distribution. Keep accompanying copyright notices and credit the feed.

© State of New South Wales (NSW Rural Fire Service). For current information go to www.rfs.nsw.gov.au.

The CLI reformats the feed, adds calendar dates and optionally filters districts.
See `references/source-notes.md` for timestamp checks and errors.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
