---
name: nsw-station-usage
description: "Read monthly Opal entry and exit counts for a named train, metro or light rail station or ferry wharf in New South Wales, Australia, retaining shared station labels and suppressed values. No daily counts, unique riders or live crowding."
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/3977df59-a1fa-422e-91ff-cfaeac355cc9/resource/f8bb2918-0540-4bb3-9ccf-f7aef04d4249/download/entry_exit.csv"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Monthly NSW station and wharf usage

Run from the skill folder with Python 3.10+ and Sydney zone data.

```bash
python3 scripts/cli.py "Central Station"
python3 scripts/cli.py "Manly Wharf" --month 2025-08 --json
python3 scripts/cli.py Aberdeen --month 2026-11 --json
```

- Search for any part of a name, ignoring case, apostrophes and accents.
  Other punctuation and repeated spaces match a single space.
  For ferries, "Circular Quay Wharf 3" matches "Circular Quay, No. 3 Wharf".
  Use "Circular Quay wharves" for the numbered wharves together.
  Default to the latest reporting month in the active file. Use
  `--month YYYY-MM` for another month (Australia/Sydney, AEST or AEDT).
  Report each station and station type separately. Keep Metro Shared
  as published. Do not assign those counts to a single mode.
- Give the monthly entry and exit counts separately, with the month,
  source, file date and UTC retrieval time. They are Opal transactions,
  not unique riders. Report **Less than 50** exactly for suppressed
  values (numeric null). Missing or invalid counts are null with label
  **unknown**. Include the warning naming each affected station and month. Never replace a missing figure with zero.
  UNKNOWN denotes trips with a tap on and no tap off.
- Counts of results refer to station/type listings in the selected month.
  An unmatched name leaves usage unknown. Report any coverage or freshness
  warnings, including the count and names of skipped rows in partial files.
  Only the current monthly file is used. It excludes the retired
  historical series and typical-day samples.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/train-station-entries-and-exits-data).
The [open data licence](https://opendata.transport.nsw.gov.au/datalicence)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed sample select, pair and reformat data. See [source notes](references/source-notes.md).

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.
