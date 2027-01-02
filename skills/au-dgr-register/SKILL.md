---
name: au-dgr-register
description: "Search Australia’s ABN Lookup deductible gift recipient (DGR) lists by name or ABN. Distinguishes entities from their funds, authorities and institutions, with status dates and item numbers. No personal tax advice or deduction eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Government ABN Lookup"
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
  thecolab.source_url: "https://abr.business.gov.au/Tools/DgrListing"
  thecolab.allowed_domains: "abr.business.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian deductible gift recipients

Search one [ABN Lookup DGR list](https://abr.business.gov.au/Tools/DgrListing)
at a time. Use `entities` for endorsement in an entity's own right.
Use `funds` for separately listed funds, authorities and institutions.
Check both when the scope is unclear.

```bash
python3 skills/au-dgr-register/scripts/cli.py entities --name "World Vision Australia"
python3 skills/au-dgr-register/scripts/cli.py funds --abn "28 004 778 081" --json
python3 skills/au-dgr-register/scripts/cli.py funds --abn 16001669236 --offset 1 --limit 2 --json
```

- An ABN matches exactly. A name matches a case-insensitive substring of
  the entity or fund name. Matching ignores accents and quotes and treats
  dashes and underscores as spaces. Full stops can be skipped or read as
  spaces, so both ACT and St Philip’s can match dotted spellings.
  Check the printed fund name even if the operator matches.
  `missing_fund_names_in_file` counts unnamed
  funds among readable records. A name search may miss them. Null fields
  mean unknown. Report `skipped_count` and `skipped_records` when present.
- Quote the list, item, DGR status date, ABN status and exact names together.
  A status date may be in the future. Cancelled ABNs appear in these files.
  A fund listing alone says nothing about the operator's own endorsement.
  No tax advice, history, receipt checks or deduction decisions.
- Cite the download URL, report run time (zone unspecified) and UTC
  retrieval time. `latest_data` is the report run date. Follow `next_offset`
  until null for all matches. Limits are 1–50 rows, default 10.
  Counts include repeated ABNs. Records may change between calls.

The [ABN Lookup disclaimer](https://abr.business.gov.au/Home/Disclaimer)
describes free access to a partial register without guarantees of accuracy,
currency or completeness. No general reuse licence was identified.
For specific agents [robots.txt](https://abr.business.gov.au/robots.txt)
disallows automated access to this path. Check that your use is allowed.
It signals reference use and no AI training. See [source notes](references/source-notes.md).

A report with no records exits 6. Unmatched filters and offsets past the
end exit 2 on a complete report, or 6 if skipped rows leave the page uncertain.
