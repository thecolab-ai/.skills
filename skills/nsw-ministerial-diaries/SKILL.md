---
name: nsw-ministerial-diaries
description: "Find NSW, Australia ministers’ diary disclosures by portfolio, year and quarter with links to official meeting PDFs. Index only, excludes meeting contents and attendance verification."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "The Cabinet Office, NSW Government"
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
  thecolab.source_url: "https://www.nsw.gov.au/departments-and-agencies/cabinet-office/access-to-information/ministers-diary-disclosures"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# NSW ministers' diary disclosures

Read the NSW Government [Cabinet Office index](https://www.nsw.gov.au/departments-and-agencies/cabinet-office/access-to-information/ministers-diary-disclosures)
and one annual page. No key required.

```bash
python3 skills/nsw-ministerial-diaries/scripts/cli.py find --portfolio Transport --json
python3 skills/nsw-ministerial-diaries/scripts/cli.py find --year 2023 --portfolio Treasurer
python3 skills/nsw-ministerial-diaries/scripts/cli.py find --year 2025 --quarter 4 --portfolio Premier --json
```

- `--year` defaults to the newest linked year. `--quarter` takes 1 to 4
  (calendar quarters, Australia/Sydney). An unlisted year or quarter
  gives exit 2. A missing period cannot establish absence of meetings.
- `--portfolio` is a case-insensitive substring of the published label.
  “Premier” can include Deputy Premier. Names and responsibilities change.
  A valid substring search with no hits returns exit 0 with a warning
  and annual listing count. An empty source list returns exit 6.
- Give the quarter heading, full label and link. A disclosure can cover
  part of a quarter or appear under more than one. The index cannot
  confirm attendance, file contents or availability.

`--json` returns `meta` and `results` via `scripts/provenance.py`. Report
annual listings, published quarters, matches, distinct matched PDF links,
warnings and UTC retrieval time. `latest_data` is the latest quarter
listed that year. `paging_complete` covers the chosen annual page.
See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live.

[robots.txt](https://www.nsw.gov.au/robots.txt) disallows automated access
to the `/sites/default/files/noindex/` path. Check that your use is allowed.
This skill only reads the indexes and never opens PDFs.

[Copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)
permits commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
with exceptions for insignia, logos, trade marks, third-party material,
separately licensed content and NESA material. Preserve related notices
and credit these reformatted listings as follows.

© State of New South Wales. For current information go to www.nsw.gov.au.
