---
name: nz-education-providers
description: "Find New Zealand education providers by name and location on NZQA, then check an organisation number, published international student Code signatory statement and provider category by NZQA detail ID. Excludes qualifications, enrolment and visa advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Qualifications Authority"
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
  thecolab.source_url: "https://www.nzqa.govt.nz/providers/index.do"
  thecolab.allowed_domains: "www.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ education providers

Use the [NZQA provider directory](https://www.nzqa.govt.nz/providers/index.do)
to search by name, then follow a specific detail ID. For providers of a
particular qualification use nzqa-qualifications.

~~~sh
python3 scripts/cli.py --name Yoobee --limit 3 --json
python3 scripts/cli.py --id 932410001 --json
python3 scripts/cli.py --id 29405001
~~~

- Search the complete listing locally by name substring, ignoring case,
  macrons and apostrophes. Dashes count as spaces. Results may include aliases and multiple locations.
  Report any skipped row numbers and treat the count as partial.
  The total counts listing rows, including repeats. A blank location is
  unknown. The local limit is 20 by default, up to 1000. Report returned
  and total counts and flag partial coverage when paging_complete is false.
- Use the exact provider_id from a result link. The organisation number
  and location number are separate fields. The profile name can differ.
- Quote the NZQA international student Code statement exactly. Missing
  statements, categories and dates are unknown. Never infer permission
  to enrol international students, current registration or absence of
  restrictions. Check the original profile for notes and statutory actions.
- Preserve first registration dates as printed, including two-digit years.
  These are NZ calendar dates. NZQA provides no register update timestamp.
  Freshness is unknown. Include the source URL and UTC retrieval time.
- A name with no match in the fully read register, or invalid input, exits 2.
  An ID that NZQA says has no provider exits 0 with no results. That does
  not show whether an organisation is registered. An empty register exits 6.
- Exit 4 means blocked or limited, 5 unavailable and 6 changed or incomplete
  pages, including unreadable rows when nothing else matched. Stop on a block.

[NZQA copyright](https://www2.nzqa.govt.nz/about-this-site/copyright/)
applies. Attribute NZQA under CC BY 4.0 with the stated exceptions.
NZQA requires an application for permission for commercial use.
See the [disclaimer](https://www2.nzqa.govt.nz/about-this-site/disclaimer/)
and [source notes](references/source-notes.md).
