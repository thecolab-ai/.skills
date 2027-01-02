---
name: au-skilled-occupations
description: "Search Australia’s Home Affairs skilled occupation table by job title or ANZSCO code. Read printed code editions, list labels, assessing authorities, visa entries and caveat markers. No caveat details, current legal status or eligibility assessment."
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
  thecolab.source_url: "https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list"
  thecolab.allowed_domains: "immi.homeaffairs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Skilled occupation codes and assessing authorities

Read the [Australian Home Affairs combined occupation table](https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list)
from this skill folder. For historical invitation scores use
`au-skillselect-invitations` instead.

```bash
python3 scripts/cli.py --occupation "Accountant (General)"
python3 scripts/cli.py --code 362511 --json
```

Search titles by case-insensitive substring or match a six-digit ANZSCO code
in any printed edition. Accents, macrons and apostrophes are optional.
Omit parentheses to search for `Accountant General`. Include them to
restrict a search to a printed qualifier such as `(General)`. Both filters
narrow the same rows locally. Omit both for the whole table.

- Include the occupation, each `anzsco[].printed` label with its edition and
  scope, all `occupation_lists` and every `assessing_authorities` label.
  Keep different codes separate. A null authority means unknown.
  `authority_names` maps labels to the names printed in the page panels.
- Quote `visa_entries[].printed` with its stream and any `caveat_marked`
  flag. False means no marker displayed. An empty list means no labels
  displayed and null means the entries could not be verified. Never
  present these historical listings as current options.
- Preserve row warnings for missing authorities and identify skipped rows. Never guess which edition the publisher intended
  if an edition appears twice. Do not equate historical RSMS ROL with ROL.
- Give the source URL, page edit date (`meta.latest_data`, zone unspecified),
  retrieval time in UTC, and `returned` of `total_rows`. Preserve the warning
  and `legislative_instruments` link. The table contains historical entries.
  Individual update dates are unknown. This lookup omits caveat details.
  Presence or absence cannot establish current eligibility.

Credit **Australian Government Department of Home Affairs** and note any
filtering or date normalisation. The [copyright and disclaimer](https://www.homeaffairs.gov.au/access-and-accountability/using-our-website/copyright-and-disclaimer)
state [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)
for covered material. Exceptions include the Commonwealth Coat of Arms,
departmental logo, third-party material and material marked otherwise.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
page. JSON uses `scripts/provenance.py`.
