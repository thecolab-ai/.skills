---
name: wa-legislation
description: "Look up Western Australian Acts by title prefix or register ID, including ceased Acts. Returns register labels, assent and consolidated version dates and document links. Excludes subsidiary legislation, gazettes and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Parliamentary Counsel’s Office, Western Australia"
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
  thecolab.source_url: "https://www.legislation.wa.gov.au/legislation/statutes.nsf/actsall.html"
  thecolab.allowed_domains: "www.legislation.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Western Australian Acts

Use the [Acts in force and ceased register](https://www.legislation.wa.gov.au/legislation/statutes.nsf/actsall.html)
without a key. Search by the start of the title, then look up its ID for
the consolidated version.

```bash
python3 skills/wa-legislation/scripts/cli.py search "Residential Tenancies" --json
python3 skills/wa-legislation/scripts/cli.py search "Criminal Code"
python3 skills/wa-legislation/scripts/cli.py lookup a693
python3 skills/wa-legislation/scripts/cli.py lookup a147262 --json
```

- `search` fetches one complete letter index. Use two or more characters,
  case-insensitive, starting A–W, Y or Z. Quote the printed Act number,
  title, register listing and link. The total and matches count entries.
  An alias and citation may point to the same Act. The index supplies
  a year in the Act number where available and no update date.
  A valid prefix with no matches returns exit 0, the entry count and
  a warning. An unsupported initial returns exit 2. A missing or empty
  register table returns exit 6.
- `lookup` returns the register's assent date and consolidated version,
  including its suffix, currency start, currency end label and PDF link.
  `latest_data` is the currency start. A historic start can still appear
  alongside “Current”. “Repealed” is a label without a repeal date.
  Never infer commencement or the law applicable to an event. Check
  the linked Act for the version history. Historical coverage varies.

`--json` returns `meta` and `results` via `scripts/provenance.py`. Give the
source, counts, warnings and UTC retrieval time. Dates are WA calendar
dates (AWST, UTC+8 all year). `paging_complete` covers the requested
register page. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

[Copyright and licence](https://www.legislation.wa.gov.au/legislation/statutes.nsf/copyright.html)
permits commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Exceptions include government insignia, trade marks, third-party IP,
out-of-copyright material, the Gazette and website design and branding.
Include © State of Western Australia and `meta.attribution` with these
reformatted results. Do not imply government endorsement.
