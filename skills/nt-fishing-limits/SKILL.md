---
name: nt-fishing-limits
description: "Look up Northern Territory, Australia recreational fish and crab possession limits by listed species or group. Includes vessel rules, protected species, size notes and area exceptions from the NT summary. Excludes real-time closures, legal clearance, catch calculations and commercial fishing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/marine/recreational-fishing/possession-and-size-limits/possession-limits-for-fish"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory recreational fishing possession limits

Search the two NT summary tables for text in a listed species or group
name. Matching ignores case, accents, quotes and differences in spacing or dashes.
Include all matching rows and their qualifiers. When a label is absent, the
CLI also checks the protected list and swim bladder wording. Use
`"protected species"` for the whole protected section.

```bash
python3 skills/nt-fishing-limits/scripts/cli.py barramundi --json
python3 skills/nt-fishing-limits/scripts/cli.py crab
python3 skills/nt-fishing-limits/scripts/cli.py prawns --json
python3 skills/nt-fishing-limits/scripts/cli.py sawfish --json
```

- For `record_type: rule`, give the section and full `special_controls`.
  The limit and flags are null. Never apply a broader group's allowance.
  `meta.total` counts the two tables only.
- Give the source date, table scope and the whole special controls cell
  with each limit. Preserve combined groups, counts, litres, shell or
  fillet conditions and measurement types. These are possession limits.
  Do not convert them to a daily catch allowance.
- Include the general limit, protected species and applicable vessel
  wording from `meta`. A No in the at-risk column can still accompany
  a local vessel restriction. A null flag means unlisted. Keep conflicting
  wording together, particularly maximum length and over-length rules.
- A substring may appear in an exclusion such as other than mud crab.
  Never assign the residual all-other-fish row to an unrecognised name.
  Keep separate swim bladder restrictions with any relevant answer.
- The [NT Government summary](https://nt.gov.au/marine/recreational-fishing/possession-and-size-limits/possession-limits-for-fish)
  cannot establish whether a catch is legal. Check current
  [area rules](https://nt.gov.au/marine/recreational-fishing/rules-for-fishing-in-specific-areas/introduction)
  and other restrictions separately. No catch arithmetic or legal advice.
- `latest_data` is the page modification timestamp, zone unspecified.
  NT local time is ACST (UTC+9:30) year-round. Retrieval is UTC.
  See [source notes](references/source-notes.md).

## Restricted use

Credit Northern Territory Government. Its [copyright notice](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reuse to permitted fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No open licence
was identified for this page. The fixture uses sample species and notes.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixtures
and one live lookup. `scripts/provenance.py` formats results.

Keep `warnings` and the `meta.skipped` count with partial results. A search
without a verified match on a partial page exits 6. Incomplete shared
controls also give exit 6.

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
