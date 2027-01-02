---
name: nsw-crime
description: "Look up recorded offences by local government area in New South Wales, Australia, Greater Sydney, Regional NSW or statewide. Returns BOCSAR counts and rates per 100,000 for the latest two annual periods. No suburb figures or safety ratings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Bureau of Crime Statistics and Research"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://bocsar.nsw.gov.au/statistics-dashboards/crime-and-policing/lga-excel-crime-tables.html"
  thecolab.allowed_domains: "bocsar.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW recorded offences

Use `areas` for published names. Use `major` for the 13 major offences
or `offences` for all populated rows in the offence summary, including
fraud, coercive control, manslaughter and theft from a dwelling.
NSW and Regional NSW are accepted. Local names can end in LGA.
Sydney is the local government area. Greater Sydney is separate.
In Custody is a reporting category. Matching ignores case, accents,
apostrophes and dash style. `--offence` matches a label fragment.
Check the returned labels, as "domestic violence" also matches
"Non-domestic violence related assault".

```bash
python3 skills/nsw-crime/scripts/cli.py areas --json
python3 skills/nsw-crime/scripts/cli.py major Blacktown
python3 skills/nsw-crime/scripts/cli.py offences "Sydney LGA" --offence "steal from dwelling" --json
python3 skills/nsw-crime/scripts/cli.py major "New South Wales" --offence robbery --json
python3 skills/nsw-crime/scripts/cli.py major "Unincorporated Far West" --offence assault --json
```

- Each result gives the previous and latest non-overlapping 12-month
  periods in NSW local calendar months. Always report both period labels
  when comparing. The directory update date is separate.
- Murder and manslaughter count **recorded victims**. The other rows count recorded
  incidents reported to or detected by police. Rates are per 100,000
  population. Null means BOCSAR marked the rate "nc" (not calculated).
  A zero count or rate remains zero. Never sum rows into a crime total or
  infer an individual's risk.
- In `offences`, robbery overlaps the three weapon breakdowns. Preserve
  the warning that individual robbery subtype rates are unreliable.
  The workbook contains rate values
  outside the major block despite a footnote limiting rates to major offences.
- Give the source link and UTC retrieval time. The bureau requires the
  acknowledgement "Source: NSW Bureau of Crime Statistics and Research".
  [Department copyright terms](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html)
  specify CC BY 4.0 unless otherwise stated, with exceptions including
  logos, third-party and personal material. Identify adaptations.
- `total` covers the directory or selected block before filtering.
  Report `skipped_count` and `skipped` for partial responses.
  `returned` counts the rows shown. There are no additional pages.

See [source notes](references/source-notes.md) for parsing and freshness.
`scripts/provenance.py` formats results. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live area.

BOCSAR robots.txt excludes search and HTML pages with query strings, which this lookup avoids.
