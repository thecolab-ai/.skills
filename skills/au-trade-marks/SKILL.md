---
name: au-trade-marks
description: "Australian trade mark details by number from IP Australia. Read the recorded status, words, image description, kind, filing and renewal dates, classes and goods or services. Excludes ownership, similarity searches, legal conclusions and brand availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "IP Australia"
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
  thecolab.source_url: "https://search.ipaustralia.gov.au/trademarks/search"
  thecolab.allowed_domains: "search.ipaustralia.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian trade marks by number

Read a public detail page from [Australian Trade Mark Search](https://search.ipaustralia.gov.au/trademarks/search). Supply the Australian number without leading zeros. Grouping by thousands with commas or spaces is accepted, as in `"AU trade mark no. 2,000,000"`. International registration numbers can appear separately in the result.

```bash
python3 skills/au-trade-marks/scripts/cli.py 1234567
python3 skills/au-trade-marks/scripts/cli.py 2100000 --class 35 --json
python3 skills/au-trade-marks/scripts/cli.py 2300000 --json
```

- Report the recorded status as published, including any qualification. Give the priority date and basis separately from the filing, entry, registration and renewal dates. These are calendar dates. The page has no verified last-update timestamp. Include the source URL and UTC retrieval time.
- One record is returned without paging. `--class` selects an Australian goods or services description while retaining all published class numbers. Give `classes_returned` and `classes_total`. Omit this option to read all descriptions. Missing words, image descriptions and dates are unknown. For figurative marks, `image_description` is the published text.
- The [search disclaimer](https://search.ipaustralia.gov.au/trademarks/disclaimer) warns that third-party information may have errors, rights may be restored and legal proceedings may affect status. No inference about availability, infringement or current enforceability follows. This summary excludes images, parties, endorsements, opposition details, history and overseas specifications.
- Report `skipped_count` and `skipped_classes` for unreadable descriptions. A class omitted by a filter is separate from a skipped one. An unreadable requested class or a record without any verifiable class panels exits 6.
- Invalid input, a missing page or absent class exits 2. Blocked and unavailable requests exit 4 or 5. Changed, incomplete or inconsistent records exit 6.

Credit IP Australia. No open licence was verified for third-party material. Check the [copyright notice](https://www.ipaustralia.gov.au/about-us/about-this-site/copyright) before reuse. See [source notes](references/source-notes.md).

IP Australia’s robots.txt allows /trademarks paths as an exception to its general restriction.
