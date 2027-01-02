---
name: au-treasury-foi
description: "Search Australian Treasury's freedom of information (FOI) disclosure log by title, FOI number and release year. Returns release dates and record links. Excludes document text, request submission and separate agency logs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Treasury"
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
  thecolab.source_url: "https://treasury.gov.au/the-department/accountability-reporting/foi-disclosure-log"
  thecolab.allowed_domains: "treasury.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Australian Treasury FOI releases

Search the [disclosure log](https://treasury.gov.au/the-department/accountability-reporting/foi-disclosure-log)
including FOI matters managed by Treasury for other bodies. No key required.
[robots.txt](https://treasury.gov.au/robots.txt) disallows automated access
to this path. Check that your use is allowed.

```bash
python3 skills/au-treasury-foi/scripts/cli.py search "procurement" --year 2026 --json
python3 skills/au-treasury-foi/scripts/cli.py search --number 3413
python3 skills/au-treasury-foi/scripts/cli.py search "tax" --limit 2 --offset 1 --json
```

Search uses case-insensitive substrings of the title and printed FOI
number. A release year must be four digits. Number cells can be missing
(null), repeated, lists or ranges. Ranges are not expanded. Never infer a
number from a URL. Cite the title, release date, record link and any row
warnings. Records may link to working papers that do not reflect Treasury
views. This reads the index only. It cannot confirm file availability.

`--json` returns `meta` and `results` via `scripts/provenance.py`. Report the
total log rows, matched and returned counts, warnings and missing numbers.
`paging_complete` covers the source table. For local slices use `--limit`
(default 10, maximum 100) and zero-based `--offset`. Continue with
`next_offset` until null. The site may change between calls.

`latest_data` is the newest release in the table. Preserve Australian
calendar dates as displayed. No release hour or time zone is specified
in the visible dates. Retrieval is UTC. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

[Copyright and disclaimer](https://treasury.gov.au/copyright-disclaimer)
permits commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except for the Commonwealth Coat of Arms, department logo and third-party
material. Attribute **© Commonwealth of Australia**. This output selects
index fields and reformats dates. Check separate terms on linked files.
