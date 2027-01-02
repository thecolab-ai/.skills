---
name: nsw-tenders
description: "Search open New South Wales government tenders and other procurement opportunities in Australia by keyword or reference on buy NSW. Returns agency, listing description, categories and listed closing time. No contract awards, tender documents or bids."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Treasury"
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
  thecolab.source_url: "https://buy.nsw.gov.au/opportunity/search/"
  thecolab.allowed_domains: "buy.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Open buy NSW opportunities

Read a page of the [New South Wales opportunities hub](https://buy.nsw.gov.au/opportunity/search/).
Includes tenders, proposed opportunities, expressions of interest and supplier schemes.
Keep the type. A proposal closing time can differ from the eventual bid deadline.
No login or bid submission.
This site can intermittently return blank pages even after a successful search.
Use an Australian connection if available and stop on a refusal.

```bash
python3 skills/nsw-tenders/scripts/cli.py --query water
python3 skills/nsw-tenders/scripts/cli.py --page 2 --json
```

Omit `--query` to browse. The site's keyword search also accepts references and
can match the listing description. The search strips outer quotes and accents
and turns typographic dashes into hyphens, including in IDs. The source URL
shows the submitted term. Check the returned reference before identifying a
specific notice. Keep the same query and use `next_page` until `paging_finished`.
Report the page and filtered total. If `skipped_count` is positive, name
the invalid or elapsed listings in `skipped`. The source total includes them.
The order can change during paging.

Cite the notice link, listing URL, retrieval time (UTC) and exact closing text.
The list has no update date or time zone label. The elapsed time check assumes
Australia/Sydney including daylight saving. Distant closing dates can be placeholders.
Confirm timing and eligibility in the notice. Current availability is unknown.

Verified empty searches succeed. Invalid input exits 2. Empty responses and
blocks exit 4, connection failures 5 and unverified pages 6. A non-empty
range with no usable cards also exits 6. Treat errors as unknown.

State of New South Wales, NSW Treasury. For current information go to buy.nsw.
The [terms of use](https://www.info.buy.nsw.gov.au/terms-of-use) allow unamended
personal, in-house or non-commercial use and restrict commercial reproduction,
alteration and transmission without permission. The [copyright page](https://www.info.buy.nsw.gov.au/copyright)
lists CC BY 4.0 for NSW Government material with exceptions including third-party
and supplier content. Keep attribution and obtain permission for restricted uses.
[Source notes](references/source-notes.md)

The buy.nsw robots.txt excludes /search, outside the opportunity listing used here.
