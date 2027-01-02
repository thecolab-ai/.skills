---
name: nt-mvr
description: "Check a Northern Territory Motor Vehicle Registry office in Australia for its published address, phone contact, counter hours, theory test hours and closure notices. No live opening, test bookings or queue estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/driving/mvr"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Motor Vehicle Registry offices

Look up one branch in the [MVR directory](https://nt.gov.au/driving/mvr).
Use the street address and quote the full schedule for the requested service.
Give any closure entries and site notices with their links. The notices can
apply across government and may need checking for that branch.

```sh
python3 scripts/cli.py darwin
python3 scripts/cli.py "Tennant Creek" --json
python3 scripts/cli.py jabiru --json
```

Choose Darwin, Casuarina (post shop), Palmerston, Alice Springs, Katherine,
Tennant Creek, Nhulunbuy, Jabiru or Yulara. Quote multiword names or use hyphens.
The full branch heading also works, including the MVR prefix. Matching ignores
accents and curly quotes. Give `phone_contact` with its call hours separately
from counter and test hours. The number can be shared across branches.
Times are local ACST (UTC+09:30 year round). Preserve yearless dates and exclusions.
A blank closure list (`listed_closures: null`) leaves exceptions unknown.
If `meta.partial` is set, include `meta.warning` with the skipped closure
count and labels. Never infer opening today or a test slot from a published schedule.

JSON returns one branch in `results`. In `meta`, `latest_data` is the branch page
modification time. It does not date individual hours or notices. Include this
and the retrieval time and source link. Exit 2 means invalid input, 4 blocked
or throttled, 5 unavailable and 6 changed or incomplete page.
Some cloud requests receive HTTP 403. Use a home connection if blocked.

[NT Government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing (private study,
research, criticism or review), express Creative Commons licensing or permission.
No general commercial reuse licence was identified. See [source notes](references/source-notes.md).

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
