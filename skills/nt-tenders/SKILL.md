---
name: nt-tenders
description: "Search Northern Territory Government tenders and quotations in Australia by title, description, notice number, agency or category. Returns current-list entries and published ACST closing times. No bid submission, awards or eligibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "government"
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
  thecolab.source_url: "https://tendersonline.nt.gov.au/Tender/Search/Current"
  thecolab.allowed_domains: "tendersonline.nt.gov.au,nt.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory tenders and quotations

Use the [Current list](https://tendersonline.nt.gov.au/Tender/Search/Current)
to find a notice by title, description, number, category or agency. Searches match
a substring in any one field across all pages. Include or omit the Quote or
Tender prefix on a reference. Case, accents, quotes and dash styles are ignored.
Omit the filter to list every current card in portal order.

```sh
python3 scripts/cli.py --find "Alice Springs"
python3 scripts/cli.py --find "Information Technology" --json
python3 scripts/cli.py --json
```

Report the full title, reference, agency, category, detail link, closing time
in ACST (UTC+09:30 year round) and retrieval time. Quote and Tender are card
labels. A request for information can appear under Quote. The Current tab
does not confirm bids are being taken. Flag any deadline already passed at
retrieval. Refer to the notice and amendments for changes. This lookup omits
documents, contacts, responses, awards and account functions.

In JSON, `meta` contains the list URL, UTC retrieval time, page URLs and
counts, total and matched counts, and paging completeness. The cards give no
list update time, so `latest_data` is null. Each row in `results` includes the
published deadline, `deadline_passed_at_retrieval`, card `description` (null if
absent) and `matched_fields`. Identify description-only matches. Report
`meta.skipped_count` and `meta.skipped` for partial results. Exit 2 means invalid
input or no match, 4 blocked or throttled, 5 network failure, and 6 a changed
or incomplete list. A verified zero count exits 0. See [source notes](references/source-notes.md).

The portal's [Content disclaimer](https://tendersonline.nt.gov.au/Tender/Search/Current#disclaimerModal)
gives no assurance of accuracy or completeness. The [NT Government copyright
conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy) restrict
reuse to permitted fair dealing, explicit Creative Commons terms or permission.
No general commercial reuse licence for these notices was identified.
