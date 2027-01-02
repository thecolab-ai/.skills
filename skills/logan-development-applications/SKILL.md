---
name: logan-development-applications
description: "Look up decided or undecided development applications in Logan City, Queensland, Australia by suburb, address text or DA number. Returns council records, dates and decision details. No building permit advice or live assessment tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "logan"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Logan City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services5.arcgis.com/ZUCWDRj8F77Xo351/arcgis/rest/services/Logan_City_Undecided_Development_Applications/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Logan City development applications

Choose one nightly council list and one filter. Use an exact suburb or
application number, or an address fragment such as a street name.
DA numbers can use slashes or the dashes in council links. Matching folds
case, accents and quotes. Street ranges accept en dashes and the search
handles council's extra spacing around QLD. A street can span multiple suburbs.
Inspect the property address on every match.

```bash
python3 skills/logan-development-applications/scripts/cli.py search undecided --suburb Beenleigh --limit 2 --json
python3 skills/logan-development-applications/scripts/cli.py search undecided --suburb Beenleigh --limit 2 --offset 2 --json
python3 skills/logan-development-applications/scripts/cli.py search decided --number SP/175/2026
python3 skills/logan-development-applications/scripts/cli.py search decided --address 'Main Street' --limit 3 --json
```

- **Undecided** is described by council as properly made undecided SPA
  and PA16 applications since 3 July 2017. The layer also includes earlier
  lodgements. Keep them and report totals across all matching dates. Never
  label that total as a count since July 2017. Quote the decision status
  and any published due date.
- **Decided** covers applications lodged with and decided by Logan City
  Council since January 2010. Give the status, decision type and dates where
  supplied. A decided record alone does not establish approval.
- Dates are calendar dates for Queensland (AEST, UTC+10 year round).
  `latest_data` is the layer's last data edit in UTC. Give that timestamp,
  the source URL and UTC retrieval time with the answer. Null means unknown.
- Count rows. The same number can occur against multiple properties,
  amendments or stages. Keep the DA number, amendment, stage and council link
  together. Use the published lot/plan, zone and division to distinguish properties.
  Do not derive dates from the number. Applicant names are omitted.
- Newest lodgements first. `--limit` defaults to 20 (1–100). Report `total`
  and `returned`. Repeat the same query with `--offset` set to `next_offset`
  until `paging_complete` is true. Start at offset zero for full coverage.
  Report `skipped_count` and `skipped` for partial pages. The offset includes skipped rows.
  Restart if the layer timestamp or count changes. Missing matches in one
  list cannot establish absence from the other.

Logan City Council publishes the [decided](https://www.arcgis.com/home/item.html?id=2cbef3aeff1048bbb880288825765fb2)
and [undecided](https://www.arcgis.com/home/item.html?id=50489a44f46b45b5857bcc7f9aa95f20)
data under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Credit Logan City Council and identify any changes.

See [source notes](references/source-notes.md) for fields and checks.
`scripts/provenance.py` formats results. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.

The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
