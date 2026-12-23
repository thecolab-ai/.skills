---
name: otago-polytechnic-fees
description: "Look up international programme tuition, scholarship column, intake, duration, location, level and overall IELTS at Otago Polytechnic in New Zealand. Excludes domestic fees, scholarship eligibility, application status and additional costs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Otago Polytechnic"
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
  thecolab.source_url: "https://www.op.ac.nz/international/fees-and-scholarship/international-fees-table"
  thecolab.allowed_domains: "www.op.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Otago Polytechnic international fees

Read [Otago Polytechnic’s international comparison table](https://www.op.ac.nz/international/fees-and-scholarship/international-fees-table).
Run from this directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search "Civil Engineering"
python3 scripts/cli.py --search "Nursing" --json
```

Search checks part of a programme, study area or location. Case and macrons
are optional. The table repeats some programmes under multiple study areas.
Report `returned` of `total` listings and distinguish them from
`verified_programme_links` across the whole page. Keep rows together when
`conflicting_listings` flags differing details for one programme link.

- Cite the source URL and UTC retrieval time. The comparison table gives
  no overall fee year or revision date. Both are unknown. [Fees change each
  year](https://www.op.ac.nz/international/fees-and-scholarship/fees-for-international-students).
  Check the linked programme for the intended intake before relying on a fee.
- Quote tuition in NZD per year. Additional costs are excluded. Quote
  “Scholarship applied” exactly as a separate column. Its value alone
  establishes neither a reduction nor a final amount due. Blank cells are
  unknown. No domestic fees or scholarship eligibility checks.
- Keep intake text and conditions, including any asterisk and the
  corresponding July engineering note in `source_notes`. Months may lack
  years. An intake listing does not establish that applications are open.
  Locations and intakes are separate lists with no implied pairings.
- One page. Name `skipped` rows if `partial`. Invalid input or a complete
  search with no match exits 2, access limits 4, network failures 5 and
  unverifiable tables or a partial search without a match 6.

The linked [website terms](https://www.xn--tepkenga-szb.ac.nz/terms-of-use)
prohibit commercial exploitation. Reproduction must be accurate,
non-misleading and non-derogatory. Logos, design, media and third-party
material are excluded. Links must avoid implying endorsement.
See [source notes](references/source-notes.md).
