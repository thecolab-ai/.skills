---
name: au-skillselect-invitations
description: "Look up Australia’s latest published SkillSelect subclass 189 invitation round by occupation. Reports minimum points invited, tie break dates and total expressions of interest invited. Excludes state nominations, eligibility checks and predictions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Government Department of Home Affairs"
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
  thecolab.source_url: "https://immi.homeaffairs.gov.au/visas/working-in-australia/skillselect/rounds/invitation-rounds"
  thecolab.allowed_domains: "immi.homeaffairs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SkillSelect invitation scores

Use the [Home Affairs invitation rounds page](https://immi.homeaffairs.gov.au/visas/working-in-australia/skillselect/rounds/invitation-rounds)
for the round labelled Current round. Run from this skill folder.

```bash
python3 scripts/cli.py --occupation Actuary
python3 scripts/cli.py --occupation Pathologist --json
```

Omit the filter to read the whole occupation table. Search is a local,
case-insensitive substring match. Quote each matching occupation in full,
including any specialisation. An absent occupation gives no evidence about
eligibility or future invitations.

- Report `meta.latest_data` as the invitation date with the source URL and
  UTC retrieval time. The table can stay online for months. A newer round
  may be unpublished. No live threshold or processing time is provided.
- `total_eois_invited` counts expressions of interest invited for subclass
  189 across the whole round. The table gives minimum scores in points.
  Do not convert the count into visa grants or assign it to an occupation.
  State and territory nominations are outside this lookup.
- Report `returned` of `table_rows` alongside `distinct_occupations`.
  Preserve warnings. Repeated occupation names stay in source order.
  A null `tie_break_date` means unknown. Keep `tie_break_printed` as
  printed and never repair an apparent year typo or infer a date.

Credit **Australian Government Department of Home Affairs** and note any
filtering or date normalisation. The [copyright and disclaimer](https://www.homeaffairs.gov.au/access-and-accountability/using-our-website/copyright-and-disclaimer)
state [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)
for covered material. Exceptions include the Commonwealth Coat of Arms,
departmental logo, third-party material and material marked otherwise.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
page. JSON uses `scripts/provenance.py`.
