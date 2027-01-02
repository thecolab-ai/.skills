---
name: nz-rhema-frequencies
description: "Look up Radio Rhema and Life FM radio frequencies in New Zealand by town or region, with AM or FM units and low-power markers. No signal predictions, transmitter licensing or station schedules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Rhema Media"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.rhema.co.nz/frequencies"
  thecolab.allowed_domains: "www.rhema.co.nz,www.lifefm.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Radio Rhema and Life FM frequencies

Run one public directory lookup with Python 3.10+ and no key. The stations
refuse some cloud servers with HTTP 403. Use a home connection.

```bash
python3 skills/nz-rhema-frequencies/scripts/cli.py rhema --region Northland --json
python3 skills/nz-rhema-frequencies/scripts/cli.py life --place Christchurch --json
python3 skills/nz-rhema-frequencies/scripts/cli.py rhema --place Whangarei
```

Omit the filter for the full single-page station list. Use either an exact
published place (including either side of a slash) or region. Case, macrons
and apostrophes are ignored. A place can have multiple frequencies. Keep all
matches with the published dial label. AM is in kHz and FM in MHz. An
asterisk marks low-power FM with limited coverage. Absence of the marker
does not establish transmitter power or reception.

JSON uses `meta` and `results` from `scripts/provenance.py`. Include the
station name, source URL, returned and total frequency counts and UTC
retrieval time. Neither directory gives a last update date. No live signal
or licence checks. See [source notes](references/source-notes.md).

[Radio Rhema](https://www.rhema.co.nz/frequencies) credits copyright to
Rhema Media. [Life FM](https://www.lifefm.co.nz/frequencies) states all
rights reserved by Rhema Media Inc. No reuse licence was found. Report
only factual dial settings and credit the station. Check permission before
republication or commercial use.
