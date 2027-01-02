---
name: nz-go-rentals
description: "Look up GO Rentals New Zealand branch addresses, office hours, car pickup, drop-off and shuttle times and after-hours conditions at airports, city and ferry or rail locations. No booking, quotes or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "GO Rentals"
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
  thecolab.source_url: "https://www.gorentals.co.nz/rental-car-locations/"
  thecolab.allowed_domains: "www.gorentals.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# GO Rentals branch hours

Use one [GO Rentals location](https://www.gorentals.co.nz/rental-car-locations/) per
lookup. Run from this skill directory. All branches accept `--json`.

```bash
python3 scripts/cli.py auckland-airport
python3 scripts/cli.py wellington --json
python3 scripts/cli.py invercargill-airport --json
```

Other names are `auckland-city`, `waiheke`, `nelson`, `greymouth`,
`christchurch`, `queenstown` and `dunedin`. Quoted branch names also work,
including `"Wellington Airport"`, `"Waiheke Island"` and `"Greymouth Railway Station"`. Use `invercargill`
for Invercargill Airport. Specify Airport or City for Auckland. Names
ignore case, macrons, quotes and dash styles.

- Report the branch address, office hours, vehicle pickup and return windows
  and any shuttle hours separately. A null shuttle field means hours unknown.
  Times are local to Pacific/Auckland. Preserve overnight ranges as printed.
- Include the after-hours conditions, including any arrangements, check-in
  deadlines or day-specific cutoffs. The Wellington page gives an office-only
  summary and describes a key drop while closed. Keep both statements.
  Use `branch_landline` for references to “the above number”. The same
  public number can appear on multiple branch pages.
- Cite the branch link, [sitemap](https://www.gorentals.co.nz/sitemap.xml)
  edit date, UTC retrieval time and warnings. Holiday hours, exact effective
  dates, fees and availability are unknown. No reservations, account actions,
  quotes, individual collection instructions or open-now determinations.

The [rental terms](https://www.gorentals.co.nz/terms/) say the hirer remains
responsible for returns outside office hours or to an airport car park until
staff check the vehicle in, including applicable charges and damage. No open
licence or commercial reuse grant found. Check rights before redistribution.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
