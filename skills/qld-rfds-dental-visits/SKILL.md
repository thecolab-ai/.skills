---
name: qld-rfds-dental-visits
description: "Find Royal Flying Doctor Service mobile dental visit dates by town in rural Queensland, Australia. Includes repeat visits and flags missing years. No live availability, bookings or clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "health"
  thecolab.source_owner: "Royal Flying Doctor Service of Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.flyingdoctor.org.au/qld/what-we-do/oral-health/"
  thecolab.allowed_domains: "www.flyingdoctor.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# RFDS Queensland mobile dental service

Look up the Royal Flying Doctor Service's [public dental schedule](https://www.flyingdoctor.org.au/qld/what-we-do/oral-health/) for rural Queensland. One read-only request returns all published visits. Use an exact town name, ignoring case, for repeat visits to one place.

```sh
python3 skills/qld-rfds-dental-visits/scripts/cli.py --json
python3 skills/qld-rfds-dental-visits/scripts/cli.py --town Collinsville
python3 skills/qld-rfds-dental-visits/scripts/cli.py --town Tara --json
```

**Dates can be historical and some omit the year.** Keep each visit separate in source order. Never infer a year, call an undated visit upcoming or treat a listed date as confirmation. The schedule can change for operational or environmental reasons. No bookings, medical advice, availability checks or access to forms.

Dates are local Queensland calendar days (Australia/Brisbane, AEST year-round). When `year` is null, use `start_day` and `end_day` with “year unknown”. ISO dates are available only when the year is printed. The source does not give a schedule update date. JSON `meta` contains the source URL, UTC retrieval time, total and returned visits and number returned without years.

[RFDS terms](https://www.flyingdoctor.org.au/legal/) reserve copyright and limit use to personal viewing. They allow temporary local viewing and one whole-page personal printout with copyright intact. Other copying, adaptation, storage, distribution, publication and commercialisation require prior written permission unless permitted by law. See [source notes](references/source-notes.md).
