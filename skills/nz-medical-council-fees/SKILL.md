---
name: nz-medical-council-fees
description: "Look up New Zealand Medical Council fees for doctor and physician associate registration, practising certificates, NZREX Clinical and other services. Returns NZD with and without GST, not eligibility or a calculated bill."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Medical Council of New Zealand"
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
  thecolab.source_url: "https://www.mcnz.org.nz/registration/forms-fees-and-checklists/fees/"
  thecolab.allowed_domains: "www.mcnz.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medical Council fees

Read the [Medical Council fee tables](https://www.mcnz.org.nz/registration/forms-fees-and-checklists/fees/).
Use for published schedule amounts, including registration, practising
certificates (PC), disciplinary levies and NZREX Clinical. No individual bills,
eligibility decisions, payments or register searches.

```bash
python3 scripts/cli.py --section NZREX
python3 scripts/cli.py --item "Annual PC" --json
python3 scripts/cli.py --section vocational --item "paying members"
```

Search section headings and item labels (including group headings) by
case-insensitive substring. Filters intersect. Omit both to list all fees.
One page is read in full. Report returned versus total schedule rows.
When `partial`, give `skipped_count` and the `skipped` labels, including
for filtered results. Exit 6 if no verified row matches an incomplete schedule.

Quote the section, group if present, full item including units and conditions,
NZD and whether GST is included. Preserve both printed prices. Keep the
effective date (NZ local), source URL, UTC retrieval time and Gazette link.
Quote any `section_note` with its table. The note below the Register
table should not be applied to unrelated sections.
The fee tables alone do not describe all exceptions. The
[2026 notice](https://www.mcnz.org.nz/assets/Gazzette-notices/2026-sl2847.pdf)
includes levies in annual PC fees and notes reduced fees for some first-time
applicants. Never add rows together or assume refund or discount terms.
Use the returned notice for the applicable period.

Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 network
failure and 6 unverifiable data or schedule period. See
[source notes](references/source-notes.md) for the annual freshness check.

The [Council privacy policy](https://www.mcnz.org.nz/privacy-when-using-our-website/)
covers personal information. No open licence or commercial reuse permission
was identified on the fee page. Check with the Council before redistribution.
