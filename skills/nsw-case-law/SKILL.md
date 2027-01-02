---
name: nsw-case-law
description: "Browse New South Wales court and tribunal decisions by citation year and court on NSW Caselaw. Lists public titles, neutral citations, judges or members, dates, amendment flags and links page by page. Excludes restricted material, full judgments, outcomes and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Caselaw"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.caselaw.nsw.gov.au/browse?display=all"
  thecolab.allowed_domains: "www.caselaw.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Caselaw decisions

Browse the [public index](https://www.caselaw.nsw.gov.au/browse?display=all)
by citation year. Requires Python 3.10+, Australia/Sydney time zone data
and public network access. Only the Browse list is fetched.

```bash
python3 skills/nsw-case-law/scripts/cli.py 2026 --json
python3 skills/nsw-case-law/scripts/cli.py 2026 --court NSWCA
python3 skills/nsw-case-law/scripts/cli.py 2026 --court "Land and Environment Court" --json
python3 skills/nsw-case-law/scripts/cli.py 2025 --court NSWCATAP --page 2 --json
```

Choose a **citation year** from 1999 through the current Sydney year.
The decision may be dated in a different year. Results are ordered by
decision date. Last publication time includes the Sydney offset where
available. Null means unknown. Keep the amendment flag as supplied.

Omit `--court` for all indexed courts and tribunals. The optional filters
are NSWSC (Supreme Court), NSWCA (Court of Appeal), NSWCCA (Court of
Criminal Appeal), NSWDC (District Court), NSWCATAP (NCAT Appeal Panel),
NSWCATCD (NCAT Consumer and Commercial Division) and NSWLEC (Land and
Environment Court). Use a code or the name in parentheses. NSWLEC
includes both commissioners and judges. The optional
`before` field identifies who heard the matter as listed in the index.

Pages start at 1 with up to 50 entries. The source total and row range
include restricted entries. JSON `meta.returned` counts public records
on this page, `restricted_omitted` counts entries withheld here. Report
both and the partial coverage warning. Report `skipped_count` and
`skipped` for unverifiable rows separately from restricted entries. Follow `next_page` with unchanged
filters. Pages may shift between calls. No complete publication or
update schedule is implied. Retrieval time is UTC.

Invalid selections exit 2, access refusals 4 and network failures 5.
Changed formats, inconsistent counts and pages with no visible public
entries exit 6. See [source notes](references/source-notes.md).

**Credit NSW Caselaw** and identify this as an unofficial listing.
Under its [policy](https://www.caselaw.nsw.gov.au/policy), respect
suppression orders and restrictions, verify the current version, retain
accurate context and keep decisions out of external indexes. Use the
citation alone as link text. Exclude linking pages from indexing where
appropriate. Omit State arms, court logos and third-party editorial
material. Avoid implying endorsement or giving legal advice. The policy
sets conditions for reuse and does not specify a separate commercial licence.

A verified response listing no decisions succeeds with empty results. Pages past the end exit 2.
