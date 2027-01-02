---
name: au-port-refusals
description: "Look up Australia's AMSA port refusal-of-access directions by ship name or IMO number. Gives historical issue and expiry dates, periods and reasons as published. Excludes operator warnings, port clearance and current ban decisions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Maritime Safety Authority"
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
  thecolab.source_url: "https://www.amsa.gov.au/vessels-operators/port-state-control/refusal-access-list-and-letters-warning-list"
  thecolab.allowed_domains: "www.amsa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Australian port refusal directions

Use the [AMSA list](https://www.amsa.gov.au/vessels-operators/port-state-control/refusal-access-list-and-letters-warning-list)
to find published refusal-of-access directions, including historical records.
Run from the skill folder.

```bash
python3 scripts/cli.py --name "Barkly Pearl"
python3 scripts/cli.py --imo 9313620 --json
```

All directions appear by default. Combine a case-insensitive name substring
and exact seven-digit IMO number to narrow the results. An IMO prefix is
optional, as in `--imo "IMO 9313620"`. A ship may have
multiple directions. Keep each with its own issue and expiry dates and the
full period text, including any qualifications. Use the published dates
even where the stated duration appears inconsistent. A null reason is unknown.

- Report the page URL, update date (`meta.latest_data`), UTC retrieval time,
  returned count and total directions. The page has a single listing.
- Include `operator` or `ism_company` as labelled for that direction when
  relevant. The ISM company text can include its identifier.
  Keep `imo_company_number` separate from the vessel's `imo` and preserve
  leading zeros. These fields do not establish the current operator.
- Give `media_release` and `media_release_url` where supplied. The label
  can omit the year. The skill reads only the list. Nulls mean unknown.
- If `meta.partial`, include `skipped_count` and the affected headings
  in `skipped`. Unverified directions could also match.
- Preserve the warning. No result or date here establishes present access
  or clearance. The separate operator warning list is outside scope.

Credit **© Australian Maritime Safety Authority 2020** and note any filtering
and formatting. [AMSA copyright](https://www.amsa.gov.au/copyright) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
specified, excluding the Commonwealth Coat of Arms, agency logo and third-party
content.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live page. JSON uses
`scripts/provenance.py`.

AMSA robots.txt excludes /search/ and requests at least 10 seconds between requests, including across runs.
