---
name: nz-electricity-consultations
description: "Check New Zealand Electricity Authority consultations and submission dates. Lists open projects or searches past consultation closing dates and official links. Excludes filing, decisions and exact closing times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Electricity Authority"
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
  thecolab.source_url: "https://www.ea.govt.nz/projects/consultations/"
  thecolab.allowed_domains: "www.ea.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Electricity Authority consultations

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py open
python3 scripts/cli.py open --search "under-frequency" --json
python3 scripts/cli.py past --search levy --json
python3 scripts/cli.py past --year 2025 --search levy
python3 scripts/cli.py past
python3 scripts/cli.py past --page 4
```

Read the [Electricity Authority listing](https://www.ea.govt.nz/projects/consultations/).
Open reads all visible open cards. A blank or missing open section exits 6.
Past-due cards carry a warning. Open --search matches all words locally
across the project and title. Total then counts matching cards only.
An unmatched open filter exits 2. Report skipped_count and skipped
titles when present. A damaged card makes the total unknown and a
partial listing without verified matches exits 6.

Past reads up to three archive pages of five entries per call. Optional
--search uses the site's keyword filter and can match more than titles.
By default both searches fold case and accents and ignore quotes. Archive search
sends dashes as hyphens, while open search treats them as spaces.
Add `--literal` to `past --search` to send the original spelling, case,
macrons and punctuation. The Authority still decides how to match it.
Use --year for one closing year listed by the Authority. A proposal's
title can refer to a different year. Keep the same year and keyword
and retain --literal if used when continuing with --page and next_page_to_check.
The archive keyword search returns the same blank first page for no matches
and for a list that failed to load. That exits 0 with total null and
paging_complete false. Say no entries were shown, not that there are none.
A blank first page of an unfiltered archive or a blank requested starting
page beyond page 1 exits 6. A blank page after a full page leaves the
result partial and the total unknown. Total is known only when the lookup
starts at page 1 and reaches the end without overlap or skipped entries. When pages share
an identical entry, it appears once and overlap_count records how many
duplicates were removed. Report the partial warning even if the last page
was reached. The archive can skip entries and shift between calls.

Quote the project, title and submission label with the link. Dates are NZ
calendar dates, without closing times. Check the linked notice for
extensions, more than one consultation round and exact times. The label
alone cannot confirm that submissions are still accepted today. The skill
does not submit feedback or fetch submissions. JSON latest_data is the
latest closing date returned, which can be in the future. Retrieval is UTC.

Credit the Electricity Authority and link to the original. Extracted
listing text with reformatted dates. [Copyright terms](https://www.ea.govt.nz/copyright-disclaimer-transparency/)
license Crown material under CC BY 4.0 unless otherwise indicated.
Branding, design, imagery, third-party work including submissions, and
market operator agreements and related material are excluded. MIT covers
code. See [source notes](references/source-notes.md).
