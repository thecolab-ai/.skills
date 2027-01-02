---
name: nsw-opal-trips
description: "Read monthly Opal trip estimates for New South Wales, Australia by travel mode and card type, including Sydney metro, train, bus, ferry and light rail. No fares, route totals or individual travel records."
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/c92c0418-8678-4e39-9c34-70be8c35f7ef/resource/c77b83d7-cdcd-4a0e-9b12-fcc159727589/download/all_modes.csv"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Opal trips

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --mode train --card Adult
python3 scripts/cli.py --mode "light rail" --month 2024-12 --card Adult --json
```

- Default to the latest published month. Use `--month YYYY-MM` for another
  Sydney calendar month. Omit filters to list published modes and card
  types for that month. Match each label exactly ignoring case. Preserve
  source categories including UNKNOWN and unallocated.
- Report the month, mode, card type, estimated trips, source URL and
  retrieval time. Estimates are decimal strings preserving source precision.
  Missing rows are unknown. The totals in metadata count rows, not trips.
- Include relevant publisher notes and warnings. December 2024 light rail
  figures are incomplete. Parramatta light rail is included from 20 December
  2024. The catalogue describes data from April 2024 but the CSV includes
  older months. Methods changed during 2024. Avoid mixing methods and do
  not combine mode, line or operator estimates. Trips can span lines.
- Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/opal-trips-all-modes).
  The [data licence](https://opendata.transport.nsw.gov.au/datalicence) is
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
  trimmed fixture select and reformat the data.

See [source notes](references/source-notes.md) for coverage checks and tests.
