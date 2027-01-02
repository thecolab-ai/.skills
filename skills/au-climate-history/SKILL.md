---
name: au-climate-history
description: "Australian weather history by station and month from NOAA GHCN-Daily. Look up daily rainfall or other precipitation in mm, maximum and minimum temperatures in °C, dates without reports and quality flags. Historical observations only. Recent dates can lag and trace precipitation is separate from zero."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NOAA National Centers for Environmental Information"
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
  thecolab.source_url: "https://www.ncei.noaa.gov/access/services/data/v1"
  thecolab.allowed_domains: "www.ncei.noaa.gov"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian climate history

Read a calendar month of observed daily weather at one Australian GHCN-Daily
station. Run from this directory. Keep leading zeros in station numbers.
A full NOAA ID such as ASN00066037 also works. The month accepts typographic dashes.

```bash
python3 scripts/cli.py --station 066037 --month 2026-11
python3 scripts/cli.py --station 014015 --month 2025-01 --json
```

Examples include Sydney Airport 066037, Darwin Airport 014015, Brisbane Aero
040842, Melbourne Airport 086282, Perth Airport 009021, Adelaide Airport
023034 and Hobart Ellerslie Road 094029. Use the six digits after ASN00
in [NOAA's station file](https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt).

- Give station, date, minimum and maximum in °C, precipitation in mm,
  source URL and UTC retrieval time. The reporting day can differ by
  element and source. No common midnight boundary or time zone is assumed.
- Include coverage. NOAA records can lag by weeks, end early or contain
  only precipitation. Days with no report and individual missing or
  flagged values are unknown. Trace differs from a measured zero.
- JSON preserves attributes and reasons for withheld values. Reporting
  days count verified source rows, even those with no usable values. Days with
  value counts are per measurement. One month is at most 31 dates, with
  no paging. An empty month cannot establish station coverage.
- When available, `meta.station_location` gives the station latitude and
  longitude in decimal degrees and elevation in metres. Use it to identify
  the observation site.
- Include `meta.skipped_count` and `meta.skipped` when reports were rejected.
  A skipped report has unknown values and does not count towards coverage.
  Duplicate dates are withheld in full.

## Terms

[NOAA's metadata](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C00861)
requests citation. Cite Menne et al. (2012), [GHCN-Daily version 3](https://doi.org/10.7289/V5D21VHZ),
NOAA National Climatic Data Center, with the station, subset and access date.
No specific reuse licence is stated there. Check rights in third-party
observations before redistribution. See [source notes](references/source-notes.md).

A verified empty station month exits 0 with `results: []`. Unreadable data still exits 6.
