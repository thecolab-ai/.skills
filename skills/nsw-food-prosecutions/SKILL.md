---
name: nsw-food-prosecutions
description: "Search the NSW Food Authority court prosecution register in Australia by trade name, council area or decision wording. Returns published offence dates, decision wording and links. Excludes penalty notices, current safety assessments and legal advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Food Authority"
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
  thecolab.source_url: "https://www.foodauthority.nsw.gov.au/offences/prosecutions"
  thecolab.allowed_domains: "www.foodauthority.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW food prosecutions

Search the [NSW Food Authority court register](https://www.foodauthority.nsw.gov.au/offences/prosecutions).
Use an Australian connection if requests time out or are refused overseas.

```bash
python3 skills/nsw-food-prosecutions/scripts/cli.py --council Blacktown
python3 skills/nsw-food-prosecutions/scripts/cli.py --trade "Roll'd" --json
python3 skills/nsw-food-prosecutions/scripts/cli.py --council Parramatta --json
python3 skills/nsw-food-prosecutions/scripts/cli.py --decision "Section 10A" --json
```

- Omit all filters to read all visible entries. All supplied filters must
  match. Local substring matching ignores case, accents, quotes and dash
  style. MidCoast and Mid-Coast match both printed council spellings.
  `--decision` matches published text, without interpreting the outcome.
  A blank or N/A trade name becomes null and cannot confirm a trade match.
- Quote the trade name, council, published offence dates and decision
  together with the link. Dates are NSW calendar text, sometimes ranges
  or inconsistent formats. Preserve the wording and line breaks. Rows
  can contain multiple parties or offences. Do not pair lines by position.
  Use the linked page for context. The separate defendant and street
  address columns are omitted. Decision text and URLs may identify parties.
- Report `total` visible rows, `returned`, `paging_complete` and any
  `partial`, skipped rows or unknown trade names. An intact empty table returns no listed prosecutions.
  A filter miss on a populated table exits 2 with all records verified, or 6 if any were skipped.
  No independent total or reliable update date is given. Retrieval is UTC.
  Offence dates cannot establish when a prosecution was published.
- The [register changes](https://www.foodauthority.nsw.gov.au/offences/subject-to-change)
  and can be corrected. Prosecutions are removed two years after first
  eligibility for publication. Ownership may change. These entries cannot
  establish current compliance. Penalty notices are a separate register.

Includes material © State of New South Wales through the NSW Food Authority,
sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.
The [copyright notice](https://www.foodauthority.nsw.gov.au/copyright)
permits reuse with attribution except branding, styles, third-party and
otherwise marked material. Advertising requires permission. Retain the
attribution above. See [source notes](references/source-notes.md).

Robots.txt excludes /search/ from crawling. This lookup reads the public register directly.
