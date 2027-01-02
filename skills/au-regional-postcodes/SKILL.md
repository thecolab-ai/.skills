---
name: au-regional-postcodes
description: "Look up Australia's designated regional area postcodes for skilled migration by state or printed postcode range. Includes category 2 and 3 wording and grant-date exceptions. No address validation or visa eligibility decisions."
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
  thecolab.source_url: "https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list/regional-postcodes"
  thecolab.allowed_domains: "immi.homeaffairs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Designated regional area postcodes

Read the [Home Affairs skilled migration postcode table](https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list/regional-postcodes)
from this skill folder.

```bash
python3 scripts/cli.py --state WA
python3 scripts/cli.py --postcode 4021 --json
```

With no filters return both category rows for every jurisdiction. Use a
full jurisdiction name or NSW, VIC, QLD, SA, WA, TAS, ACT, NT, NI (Norfolk
Island) or OTHER (Other Territories). Dotted abbreviations such as N.S.W.
work too. Filters combine locally.

- Unfiltered listings include the page's `meta.category_2_places` when
  printed. This list does not map individual places to postcode ranges.
- If `meta.partial` is true, report `skipped_count` and the jurisdictions
  and categories in `skipped`. Leave any affected classification unknown.
- A four-digit `--postcode` searches printed numbers and inclusive
  ranges. Report `matched_range` and the category label. Preserve any
  asterisk. For postcode searches, `exception` applies only to the matched
  range and is null for unstarred matches. For state listings, quote the
  exception only for the starred ranges in that row.
- Without a state, show `meta.conditional_rules` separately, even on a
  numeric miss. A printed range may overlap a territory. For example,
  check the ACT rule before interpreting a NSW range containing 2600.
  With `--state`, a whole-jurisdiction rule has a null `matched_range`
  and assumes the address is in that jurisdiction. WA, SA and Tasmania
  exclude their category 2 ranges from the category 3 fallback.
  A failed postcode search leaves classification unknown. Never infer
  address validity, the applicable law or visa eligibility.
- Include the source URL, page edit date (`meta.latest_data`, zone
  unspecified), UTC retrieval time, `returned` and `total_rows`.
  Preserve the warning. No effective period is given for the entire table.

Credit **Australian Government Department of Home Affairs** and note any
filtering or date normalisation. The [copyright and disclaimer](https://www.homeaffairs.gov.au/access-and-accountability/using-our-website/copyright-and-disclaimer)
state [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)
for covered material. Exceptions include the Commonwealth Coat of Arms,
departmental logo, third-party material and material marked otherwise.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
page. JSON uses `scripts/provenance.py`.
