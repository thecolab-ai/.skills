---
name: tas-legislation
description: "Tasmania, Australia — find Acts receiving Royal Assent and statutory rules gazetted in the last year by title with publication dates. Excludes commencement and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Tasmanian Government"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.legislation.tas.gov.au/"
  thecolab.allowed_domains: "www.legislation.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Tasmanian legislation

Read one annual Atom feed with Python 3.10+, system time zone data and no key.

```bash
python3 skills/tas-legislation/scripts/cli.py recent acts --json
python3 skills/tas-legislation/scripts/cli.py recent rules --title "Occupational Licensing"
python3 skills/tas-legislation/scripts/cli.py recent rules --title "Nature Conservation" --json
```

- `acts` reads Royal Assents for the last year.
- `rules` reads Statutory Rules Gazetted in the last year.
- `--title` matches a case-insensitive substring. Zero matches cover only
  that feed. A valid search with no hits returns exit 0 with a warning,
  the full feed count and zero matches. An empty source returns exit 6.
  Neither feed is a complete historical register.

Report the title, identifier, `published` date, linked `version_date` and
URL. The feed labels the date “Published”. Do not infer the exact date of
assent, commencement or current legal status from either date.

With `--json`, report `results` and the `meta` totals, warnings, source
and UTC retrieval time from `scripts/provenance.py`. `latest_data` is the
newest publication in the unfiltered feed. Dates are Tasmanian calendar
dates (Australia/Hobart). Preserve the source's `feed_updated` as printed.
Its +10 offset can appear during daylight saving. The feed has no further
pages. See [source notes](references/source-notes.md).

[Copyright and disclaimer](https://www.legislation.tas.gov.au/copyrightanddisclaimer)
permits commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except for government insignia, logos, trade marks, third-party IP and
separately licensed material. Credit the State of Tasmania and include
`meta.attribution` with these reformatted results.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
