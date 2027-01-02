---
name: nsw-board-vacancies
description: "Find New South Wales government board and committee vacancies in Australia by advertised title, region, agency or interest area. Returns listing excerpts, dates and closing times. No candidate register access or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "jobs"
  thecolab.source_owner: "The Cabinet Office, New South Wales"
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
  thecolab.source_url: "https://boards.nsw.gov.au/"
  thecolab.allowed_domains: "boards.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW board vacancies

Read public vacancy ads on the [NSW Government Boards and Committees Register](https://boards.nsw.gov.au/).
The site refused a cloud connection with HTTP 403. Use an Australian connection if needed.

```sh
python3 scripts/cli.py --search "Local Jobs First" --json
python3 scripts/cli.py --region "North Coast"
python3 scripts/cli.py --interest "Small Business" --agency Treasury --json
```

Omit filters for all readable listings. Filters intersect. Use a title substring with
`--search`, an agency label fragment with `--agency`, an area of interest fragment with
`--interest` and an exact region tag with `--region`. Matching ignores case, accents,
apostrophes and dash style and treats “and” and “&” alike. No geographic expansion.
The skill reads the public list only, without sign-in, candidate search or applications.

- Count ads by detail URL. Identical titles can represent distinct expressions of interest.
  An ad may cover several positions. Compare `excerpt` across ads for differences in roles
  and numbers of positions. Excerpts can be truncated or absent. Check the linked notice.
- Each result gives the agency label, title, interest areas, region tags, publication date,
  original closing label, ISO deadline and notice URL. Closing times assume Australia/Sydney
  (AEST or AEDT), as the register gives no zone.
- Metadata gives retrieval time in UTC, newest readable publication date, advertised total
  before filtering, returned count, pages, paging completion and any skipped ads.
  Page update time is unknown. Report any partial result with its omissions.
- Expired, future-published or unreadable ads are skipped. A verified zero exits 0. Unreliable paging or a populated register with no readable ads gives an error. Exit 2 means invalid input or no match, 3 missing time zone,
  4 blocked or rate limited, 5 fetch failure and 6 unverifiable data or no match in partial data.

## Reuse

© State of New South Wales The Cabinet Office. [Copyright](https://boards.nsw.gov.au/copyright)
licenses Cabinet Office material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Exceptions include the Coat of Arms, symbols, logos, trademarks, third-party material unless
expressly licensed, and separately marked content. Retain relevant notices. Data is filtered
and reformatted. See [source notes](references/source-notes.md).
