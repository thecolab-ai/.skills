---
name: nz-architect-register
description: "Check New Zealand architect registration by name or registration number in the NZRAB public register. Returns the listed status and record link, plus initial registration on a number lookup. Excludes firms, building practitioners and contact details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Registered Architects Board"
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
  thecolab.source_url: "https://www.nzrab.nz/Search/"
  thecolab.allowed_domains: "www.nzrab.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ architect register

Look up an architect on the [NZRAB register](https://www.nzrab.nz/Search/).
Use the name search for possible matches, then supply an exact registration
number from a result to check that record and read its initial registration.

Run from this skill directory.

~~~sh
python3 scripts/cli.py Brook --json
python3 scripts/cli.py Smith
~~~

The positional query accepts a name fragment or digits. Preserve each displayed
status, including Expired and Voluntary Suspension. A match alone does not
establish identity or current registration. A missing result leaves both unknown.
After a confirmed empty name search the CLI may try one spelling with
simplified punctuation or accents, or restore an apostrophe in names such
as OConnor. Report the alternate spelling when `searched_as` is present.
The Board can return partial name matches. `all_name_parts` checks whether
each normalised fragment occurs in the displayed name, in any order.

- Name searches show the first page only (up to 25). If more exist, report the
  partial result, refine the query or open the source for further pages.
- A number lookup requires a single exact match and checks the linked record.
  Initial registration may be a year or a New Zealand calendar date. No expiry,
  competency, conditions, practice or contact information is extracted.
- JSON includes the search URL, publisher, UTC retrieval time, returned count,
  total (null when partial), paging_complete and record links. The register has
  no stated update date on these pages. Freshness is unknown.
- Exit 2 covers invalid input or ambiguous number matches, 4 blocked or rate limited, 5
  unavailable and 6 changed or inconsistent data. Do not retry a block.

The [Board's register](https://www.nzrab.nz/Search/) shows no explicit open
licence or commercial reuse grant. Check permission for reuse. See the Board's
[privacy policy](https://nzrab.org.nz/Editable/Assets/Policies/NZRAB_Privacy_Policy_September_2026-FINAL.pdf)
and [source notes](references/source-notes.md). Use for individual lookups only.

Report any `skipped_count` and `skipped` identifiers. A confirmed empty
search succeeds with a coverage note. Unverifiable searches exit 6.
