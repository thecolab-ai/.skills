---
name: nz-pathlab
description: "Look up Pathlab New Zealand blood test collection centres by location, published hours, lunch breaks and holiday closure notices across Waikato, Lakes and Bay of Plenty. No live open status, appointments, test results or clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty"
  thecolab.category: "health"
  thecolab.source_owner: "Pathlab"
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
  thecolab.source_url: "https://www.pathlab.co.nz/locations/"
  thecolab.allowed_domains: "www.pathlab.co.nz,stockist.co"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Pathlab collection centres

Read [Pathlab locations and opening hours](https://www.pathlab.co.nz/locations/)
and the facility map on that page. Run from this directory. Search for
all words in a facility name or address, ignoring case, macrons, quotes
and address punctuation. Common abbreviations such as Mt, Rd, St and Ave
also match their full forms.
Omit `--find` to see the full published directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --find "Te Puke"
python3 scripts/cli.py --find "Mount Maunganui"
python3 scripts/cli.py --find 3112 --json
```

- Give the source, centre name, address, UTC retrieval time and New
  Zealand retrieval date. The directory has no stated update date.
  A null city or notice means unlisted. `latitude` and `longitude` are
  the directory map pin in decimal degrees, both null if unavailable or
  unreadable. Do not infer city boundaries or the exact entrance.
- Lead with the published notice and both directory-wide collection
  notes. Preserve holiday dates, lunch breaks and final-minute limits
  alongside the hours (Pacific/Auckland). Never infer live opening
  status or availability for a particular test.
- A notice can still say “today” after the printed date. Report the date
  as printed and warn about possible stale wording for every facility
  in `relative_notices`. Confirm exceptions directly with Pathlab.
- Include `returned` versus `total`, `paging_complete` and any `partial`
  warning. Identify each skipped record by name or position.
  See [source notes](references/source-notes.md).

Pathlab publishes the directory through Stockist. No open licence was
identified on the [locations page](https://www.pathlab.co.nz/locations/).
[Stockist’s service terms](https://stockist.co/terms) cover the service
and customer materials. No permission to redistribute the directory
is implied. Check permission for commercial use. MIT covers the code.
