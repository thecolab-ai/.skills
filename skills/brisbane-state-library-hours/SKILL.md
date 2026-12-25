---
name: brisbane-state-library-hours
description: "Look up regular, seasonal and public holiday opening hours for State Library of Queensland spaces in Brisbane, Australia. Includes John Oxley Library, The Edge, the Library Café and Anzac Square Memorial Galleries. No live opening or year inference."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "recreation"
  thecolab.source_owner: "State Library of Queensland"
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
  thecolab.source_url: "https://www.slq.qld.gov.au/visit/opening-hours"
  thecolab.allowed_domains: "www.slq.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# State Library of Queensland hours

Use from the skill folder. Search space names ignoring case, accents
and ampersands. Omit --space for all published tables.

~~~bash
python3 scripts/cli.py --space Anzac
python3 scripts/cli.py --space "John Oxley" --json
~~~

- Give the [hours page](https://www.slq.qld.gov.au/visit/opening-hours),
  attribution and UTC retrieval time. Times use Brisbane AEST (UTC+10).
  The tables lack a verified year or update date. Freshness is unknown.
  Never infer today's hours or apply an undated holiday to a specific year.
- Quote matching regular and seasonal rows separately, retaining the level,
  date labels, program dependencies and day-specific qualifications.
  A space can appear in just one table or under different names. An
  unmatched holiday row means unknown hours for that period.
- Include the separate public holiday and exceptional date tables from
  meta.holiday_notes. Include all readable notes, even for
  other spaces, and flag skipped notes as unknown. Preserve the stated scope
  of each. Never apply a general holiday rule to a specific venue by
  assumption or combine distinct Anzac Day entries.
- Give the number of matching space rows (returned), general rows
  (notes_count) and total source rows across all tables, excluding the
  date header. Report partial warnings and any skipped rows. Invalid
  input or no match exits 2, access refusal 4, network failure 5 and
  changed or inconclusive results 6.

© State of Queensland (State Library of Queensland). The library's
[copyright notice](https://www.slq.qld.gov.au/understanding-copyright)
licenses website text under CC BY 4.0. Attribute State Library of
Queensland and note filtering and reformatting. Different restrictions
apply to other material, including licensed eresources. Only public
opening hours text is read. See [source notes](references/source-notes.md).
