---
name: au-uv-index
description: "Look up the latest measured UV Index at Australian ARPANSA stations by city or station code. Use for current ultraviolet observations and detector availability, excluding forecasts, sun protection advice and daily peaks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ARPANSA"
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
  thecolab.source_url: "https://uvdata.arpansa.gov.au/xml/uvvalues.xml"
  thecolab.allowed_domains: "uvdata.arpansa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian UV Index

Run from the skill folder. Omit the filter to discover the stations currently
in the feed, including Antarctic sites when present.

```bash
python3 scripts/cli.py latest
python3 scripts/cli.py latest --station Perth --json
```

Match an exact station name or three-letter code, ignoring case. Quote names
with spaces. Report the station, unitless UV Index and observation time in UTC.
Keep the attribution and reliance warning in the output. A null index means
unknown. Give the `unavailable_reason`, never substitute zero. Readings older
than ten minutes are withheld. These are point measurements only.

## Data terms

[ARPANSA's developer conditions and disclaimer](https://www.arpansa.gov.au/our-services/monitoring/ultraviolet-radiation-monitoring/ultraviolet-radiation-data-information-developers)
cite [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
Use only for personal, non-commercial purposes. Preserve material unaltered.
No distribution, retransmission, promotion or commercial use without prior
written permission. Developers should notify ARPANSA of application use and
provide a URL where applicable. Accuracy, availability and completeness are
not guaranteed. These observations cannot replace professional advice.

UV observations courtesy of ARPANSA. © Commonwealth of Australia as represented
by the Australian Radiation Protection and Nuclear Safety Agency (ARPANSA).

See [source notes](references/source-notes.md) for time and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
check with Python 3. Both use a synthetic fixture matching the XML layout.
