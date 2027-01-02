---
name: au-work-holiday-caps
description: "Check Australia’s first Work and Holiday visa (subclass 462) country caps. Returns the published application status, annual visa grant cap and ballot links. No live places, ballot results, eligibility checks or subclass 417."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Brisbane timezone data and network access"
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
  thecolab.source_url: "https://immi.homeaffairs.gov.au/what-we-do/whm-program/status-of-country-caps"
  thecolab.allowed_domains: "immi.homeaffairs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# First Work and Holiday visa caps

Read the [Home Affairs country table](https://immi.homeaffairs.gov.au/what-we-do/whm-program/status-of-country-caps)
from this skill folder.

```bash
python3 scripts/cli.py --country Brazil
python3 scripts/cli.py --country India --json
```

Omit `--country` for the whole table. Match the full country name as printed,
ignoring case, accents and extra whitespace. Turkey, Czech Republic,
Slovakia and Viet Nam also match Türkiye, Czechia, Slovak Republic and
Vietnam respectively. Use the printed label in answers. An absent country
gives no evidence about eligibility. Only first subclass 462 visas appear here.

- Quote the country, `application_cap_status` and `annual_grant_cap` in visa
  grants per program year. The cap does not tell you how many places remain.
- Use `meta.program_notes` when present for the general annual opening date
  and scope of caps. Ballot dates are separate.
- Preserve the warning that changes can take up to 48 hours to appear.
  Home Affairs distinguishes a temporary pause from closure for the year.
  For CHECK BALLOT STATUS give the returned `ballot_url`. The table leaves
  ballot registration dates and results unknown.
- Include the source URL, page edit date (`meta.latest_data`, zone unspecified)
  and UTC retrieval time. Report `returned` of `total_countries` on one page.

Credit **Australian Government Department of Home Affairs** and note any
filtering or date normalisation. The [copyright and disclaimer](https://www.homeaffairs.gov.au/access-and-accountability/using-our-website/copyright-and-disclaimer)
state [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)
for covered material. Exceptions include the Commonwealth Coat of Arms,
departmental logo, third-party material and material marked otherwise.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
page. JSON uses `scripts/provenance.py`.

Unknown cap amounts or statuses remain null. Report warnings, including
`meta.skipped_count` and `meta.skipped` for unreadable country rows.
Conflicting ballot links or lists invalidate the table.
