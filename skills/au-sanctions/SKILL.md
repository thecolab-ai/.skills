---
name: au-sanctions
description: "Look up Australia's DFAT sanctions Consolidated List by name including aliases, reference or ship IMO number. Returns the published type, committee, listing information, designation instrument, control date and sanctions flags for entities, individuals and vessels. No identity matching, clearance or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Department of Foreign Affairs and Trade"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx"
  thecolab.allowed_domains: "www.dfat.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Australian sanctions Consolidated List

Search the [DFAT workbook](https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx) locally after a public download. Queries stay local.

```bash
python3 skills/au-sanctions/scripts/cli.py --name Sberbank --limit 2
python3 skills/au-sanctions/scripts/cli.py --imo "IMO 8909575" --limit 2 --offset 2 --json
python3 skills/au-sanctions/scripts/cli.py --reference 8834a --json
```

- Choose a case-insensitive name fragment (including aliases and original script), exact row reference with any suffix, or seven-digit vessel IMO number. The IMO prefix is optional. Name matching ignores case, accents, quote marks and dash variants. There is no transliteration, fuzzy matching or ownership search. Some vessels have no published IMO.
- **A matching name does not establish identity. An absent result gives no clearance.** Only the Australian [Consolidated List](https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list) is covered. No legal conclusions. Keep the source link and row references with the result.
- Report the matched spelling, name type, alias strength if present, primary reference and name, committee, control date and four flags as published on that row. If `measures_vary_within_listing` is true, explicitly report the discrepancy and leave any overall interpretation unknown. See the [DFAT column guide](https://www.dfat.gov.au/international-relations/security/sanctions/consolidated-list/guide-australias-consolidated-list). Keep `listing_information` and `instrument_of_designation` separate from the control date. Null means no published value. Birth details, addresses and the additional information column are omitted.
- Report `meta.skipped` and `skipped_rows` when present. If rows were skipped, an unconfirmed comparison of measures is null. A search without a verified hit on a partial workbook exits 6.
- The control date records a row update, not necessarily the start of a measure. `latest_data` is the workbook modification time in UTC. Include that and the UTC retrieval time. Later changes are unknown. The same URL can serve older copies. The reader rejects copies before the verified 23 December 2026 release and future files. Report the warning on files over 31 days old. A more recent release may exist.
- `total` counts matching name rows, which can include multiple names for one listing. Keep workbook order and pass `next_offset` as `--offset` until `paging_finished` on the same workbook version. Limit defaults to 5 (1–25). Exit 2 means invalid input, no match or offset outside results, 4 blocked, 5 unavailable and 6 unverifiable data.

Department of Foreign Affairs and Trade website – www.dfat.gov.au. [Copyright terms](https://www.dfat.gov.au/about-us/about-this-website/copyright) specify [CC BY 4.0 International](https://creativecommons.org/licenses/by/4.0/) except the Commonwealth Coat of Arms and otherwise noted material. Selected fields are reformatted and linked by reference. Keep attribution. See [source notes](references/source-notes.md).

DFAT robots.txt does not disallow the Consolidated List download.
