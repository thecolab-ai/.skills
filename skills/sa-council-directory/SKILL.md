---
name: sa-council-directory
description: "Look up South Australian councils listed for a suburb or locality, including places listed outside council areas. Find council switchboards, general email and postal addresses by council name. Does not resolve street addresses, exact boundaries or individual officials."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "government"
  thecolab.source_owner: "Local Government Association of South Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.lga.sa.gov.au/sa-councils/councils-listing"
  thecolab.allowed_domains: "www.lga.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian council directory

Run one lookup from the skill folder. Each request pauses 20 seconds
between the index and workbook to respect the site's crawl delay.
Space successive runs by at least 20 seconds too.

```bash
python3 scripts/cli.py --locality Woodside
python3 scripts/cli.py --council 'Adelaide Hills' --json
```

- Use a whole suburb or locality name for `--locality`. Return all rows,
  including repeats, multiple council names in one cell and Out Of Council.
  Report the entry as printed. A locality alone cannot establish
  responsibility for a specific address.
- Use part of an organisation name for `--council`. Report all matches
  with their switchboard, postal address, website and recognised general
  inboxes. A null inbox means no verified generic address was extracted.
  Both searches ignore case. Filters stay local.
- The [LGA list](https://www.lga.sa.gov.au/sa-councils/councils-listing)
  describes 68 councils. Its contact file includes other organisations
  such as the APY entry. Row counts are directory entries. The workbooks
  use different naming conventions and dates. They are searched separately.
  Always include the workbook's local as-at date (Australia/Adelaide) and
  UTC retrieval time.

Credit the Local Government Association of South Australia and identify
the selection and formatting. Its [copyright statement](https://www.lga.sa.gov.au/about/contact/copyright-statement)
places public content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions for logos, images, trademarks and some third-party material.
Specific terms take precedence. The LGA directs requests for additional
authorisations, including commercial uses, to its Media & Communications
Director. Check whether further permission is needed for your use.

See `references/source-notes.md` for completeness and contact handling.
