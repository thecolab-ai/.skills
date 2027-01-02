---
name: au-treasury-consultations
description: "List recent Australian Treasury public consultations, including exposure drafts and budget submissions, with opening dates, closing dates, published status and proposal links. Use for title searches and open or closed notices on selected pages. Excludes other agencies and cannot lodge submissions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Government Treasury"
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
  thecolab.source_url: "https://treasury.gov.au/consultation"
  thecolab.allowed_domains: "treasury.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Treasury consultations

Use this read-only index to find recent proposals, including tax and budget
consultations. No account or key is required. [robots.txt](https://treasury.gov.au/robots.txt)
blocks named agents including GPTBot and ClaudeBot sitewide and restricts /search for general crawlers. This lookup uses /consultation.

```bash
python3 skills/au-treasury-consultations/scripts/cli.py search --status open --json
python3 skills/au-treasury-consultations/scripts/cli.py search "Consumer Data Right" --pages 2
python3 skills/au-treasury-consultations/scripts/cli.py search --page 2 --status closed --json
```

Search reads one page by default, newest opening dates first. The optional
phrase matches a case-insensitive substring in the title. Choose the printed
status with `--status open` or `--status closed`. Omit it for both. Start at
`--page` (1-based) and read up to `--pages` pages (1–5). Each costs one GET.

Report matches, scanned count, pages read, total **before** filtering and any
warnings. Use `next_page` to continue. Only `paging_complete` indicates full
index coverage. A miss on recent pages cannot rule out older open proposals.
When `partial` is true, report `skipped_count` and the page, index position
and reason in `skipped`. These cards count towards `scanned` and may hide matches.
Repeated proposal links on one page make all cards sharing that link ambiguous.
They are skipped together. Some undated cards link to general information, including FAQs. Their
dates are null. Treat their availability and deadlines as unknown even
if the card says Open. A single date appears as `opens` with `closes` null.
Reversed dates are preserved with a warning. Treat the deadline as unknown
in either case. Follow Treasury's proposal, review or group links for materials.

`published_status` is the card label. Keep the date range with it. These are
Australian calendar dates. The index supplies no explicit closing hour or
time zone in the displayed dates. Check the linked page for specific cut-offs
and extensions. Never promise that submissions are still accepted.
`latest_data` is the newest verified opening date scanned, omitted if none are dated. Retrieval time is UTC.

`--json` emits `meta` and `results` via `scripts/provenance.py`. Blocks, outages
and changed pages return errors. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

[Copyright and disclaimer](https://treasury.gov.au/copyright-disclaimer)
provides material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
excluding the Commonwealth Coat of Arms, department logo and third-party
content. Attribute **© Commonwealth of Australia**. The fixtures are trimmed
Treasury cards and output reformats the dates and selects fields.

A page without readable cards exits 6. A filter miss on fully readable pages exits 0 with a coverage warning. If rows were skipped and none of the readable rows match, the answer is unknown and the command exits 6.
