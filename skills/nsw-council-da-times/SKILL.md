---
name: nsw-council-da-times
description: "Check average development application (DA) lodgement and assessment days and regionally significant DA (RSDA) referral days by council in New South Wales, Australia. Read monthly NSW Planning council league table snapshots for the current page. No forecasts, individual DA status or compliance checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Planning, Housing and Infrastructure"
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
  thecolab.source_url: "https://www.planning.nsw.gov.au/the-planning-system/housing/faster-assessments-program/council-league-table"
  thecolab.allowed_domains: "www.planning.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW council DA times

Read the Council league table under Housing on [NSW Planning](https://www.planning.nsw.gov.au/).
Run in this skill directory.

```bash
python3 scripts/cli.py --council Sydney
python3 scripts/cli.py --month 2026-07 --council Walgett --json
```

- Omit both filters to list every council in the latest snapshot.
  Council search matches part of the published name ignoring case.
  Preserve separate matches such as Sydney and North Sydney.
  Formal names like “City of Parramatta” and “Blacktown City Council”
  also work when the shorter name exactly matches the table.
- Choose a snapshot month in YYYY-MM from `available_months`.
  Earlier financial years can move off the page. Include the snapshot
  month, capture date (`latest_data`, NSW local date, Australia/Sydney),
  retrieval time in UTC, source URL and attribution.
- Quote averages in days. Assessment uses gross elapsed days including
  waits for further information. Preserve zero and report blanks as
  unknown. The snapshot month does not identify which applications
  were included. Never infer processing time for a particular DA,
  council compliance or current application status.
- The Details panel supplies `average_rsda_assessment_referral_days`.
  This measures referral time for regionally significant development
  applications. Keep it separate from the DA assessment average.
  If a panel cannot be verified, report the two verified summary values
  and mark referral days unknown. `meta.unverified_referrals` names
  affected matches. A published blank alone does not trigger a warning.
- Report `meta.skipped_count` and `meta.skipped` when councils in the
  selected snapshot are unverifiable. The warning covers the whole
  snapshot even if a council filter is used.

© State of New South Wales and Department of Planning, Housing and Infrastructure 2026.
[Copyright and disclaimer](https://www.planning.nsw.gov.au/copyright-and-disclaimer)
licenses department material under CC BY 4.0 with exceptions including
third-party content, marks and legislation. Data filtered and reformatted.
Link to the NSW Planning home page. See `references/source-notes.md`.
