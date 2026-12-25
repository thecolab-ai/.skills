---
name: nz-advertising-decisions
description: "Find New Zealand Advertising Standards Authority complaint decisions and appeals by keyword or latest listing page, with displayed dates, outcomes and links. Excludes filing complaints, legal advice and unpublished decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Advertising Standards Authority"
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
  thecolab.source_url: "https://asa.co.nz/decisions/search-browse-decisions/"
  thecolab.allowed_domains: "asa.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ advertising decisions

Read one page of recent [Advertising Standards Authority decisions](https://asa.co.nz/decisions/search-browse-decisions/).
Omit the keyword to browse in site order.

~~~sh
python3 scripts/cli.py --keyword 26/320
python3 scripts/cli.py --keyword Woolworths --json
python3 scripts/cli.py --keyword television --page 2 --json
~~~

- Keywords search the site's text, including references in complaints about
  other advertisers. A complaint number is also a keyword, not an exact filter.
- Keep the heading, decision link and any labelled complaint or appeal number,
  advertiser, date and outcome together. Report the date label. Meeting dates
  may be plural and differ from the decision date. Preserve split outcomes.
  Keep a combined competitor reference together as printed. It appears
  in `competitor_complaint_number` and also in `complaint_number` when
  there is no separate complaint number label.
- Unlabelled fields are unknown (JSON null), especially on appeals. Check
  the decision link for context and later rulings. Never present allegations
  as findings. This [recent index](https://asa.co.nz/decisions/) excludes older history.
- Pages have up to 20 listings. Report page, pages, total and returned.
  Multi-page results are partial. The index can shift between requests.
  Include the search URL and UTC retrieval time. The index update date and
  freshness are unknown. Dates within listings are NZ calendar dates.
- A keyword with no matches exits 6. The site shows "No results found." without
  the keyword, so the empty answer cannot be tied to the search. Say it could
  not be confirmed. Never report that no decision exists. Only browsing without
  a keyword can exit 0 with no results, when the site shows that notice.
  Exit 2 means invalid input or a page outside the results, 4 blocked or limited,
  5 unavailable and 6 incomplete or inconsistent source. Stop on a block.

Copyright Advertising Standards Authority. No open licence or commercial
reuse permission identified. Use for reference and link to the original.
The [robots file](https://asa.co.nz/robots.txt) allows search, specifies
reference use, excludes AI training and disallows several named crawlers.
See [privacy](https://asa.co.nz/about-us/privacy/) and [source notes](references/source-notes.md).
