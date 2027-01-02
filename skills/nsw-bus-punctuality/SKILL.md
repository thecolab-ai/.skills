---
name: nsw-bus-punctuality
description: "Find monthly on-time running rates by bus operator and contract in Sydney and outer metropolitan New South Wales, Australia from January 2023. No individual routes, live delays or cancellation rates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=buses-on-time-running"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney bus contract punctuality

Run in this folder with the repository library, Python 3.10+ and Sydney zone data.

```bash
python3 scripts/cli.py sydney --contract GSBC001
python3 scripts/cli.py outer --operator Busways --month 2024-07 --json
python3 scripts/cli.py outer --contract NISC001 --json
```

- Choose `sydney` for metropolitan or `outer` for outer metropolitan
  contracts. Use a reporting month from January 2023 (Sydney calendar,
  AEST or AEDT). Default to the latest month in the selected file.
- Match an exact contract code (initial footnote star optional), part of
  an operator label, or both, ignoring case. Operator matches also ignore accents and apostrophes
  and treat other punctuation as spaces. Omit both for the whole table.
  Annual blocks can list different contracts for one operator with
  overlapping months. Keep them separate. Counts include blank cells.
- Give operator, code, any footnote, month, published on-time running
  percentage (rounded to three decimal places), workbook URL, cell,
  file date and UTC retrieval time. Null means no figure in the cell.
  Never infer a zero, cancellation or operator change from a blank.
  Report partial results with the skipped contract rows or cells named
  in the warning. Carry forward any stale data warning. These are contract measures from
  PTIPS. See the [bus contracts](https://www.transport.nsw.gov.au/operations/buses-and-coaches/bus-contracts)
  for definitions. Avoid applying them to specific routes.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/buses-on-time-running).
The [open data licence](https://opendata.transport.nsw.gov.au/datalicence)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed fixture select and reformat spreadsheet values. See [source notes](references/source-notes.md).

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
