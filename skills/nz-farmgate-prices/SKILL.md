---
name: nz-farmgate-prices
description: "Get the average price New Zealand farmers received each year since 1986 for wheat, barley, maize, oats, beef and veal, sheepmeat (lamb and mutton), wool, raw milk, pigmeat, poultry and eggs, in NZ dollars per tonne at the farm gate, from the OECD. Use for 'what did farmers get for beef or grain last year' or long-run farm price trends. Does not give this week's schedule, saleyard or auction prices, milk payout per kg of milk solids, retail prices, or regional or grade prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "OECD"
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
  thecolab.source_url: "https://sdmx.oecd.org/public/rest/data/OECD.TAD.ARP,DSD_AGR_POLIND@DF_MONEVA,/NZL.A.PP..XDC_T?format=csvfilewithlabels"
  thecolab.allowed_domains: "sdmx.oecd.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand farm-gate prices by year

Reads producer prices from the OECD's [Agricultural Policy Monitoring and Evaluation dataset](https://sdmx.oecd.org/public/rest/data/OECD.TAD.ARP,DSD_AGR_POLIND@DF_MONEVA,/NZL.A.PP..XDC_T?format=csvfilewithlabels).
Run from this directory. Python 3.10 or later, no key.

```bash
python3 scripts/cli.py
python3 scripts/cli.py beef --last 10
python3 scripts/cli.py lamb --year 2024 --json
```

Commodities: wheat, barley, maize (corn), oats, beef and veal, sheepmeat (`lamb`, `mutton`), wool, raw milk, pigmeat
(`pork`), poultry meat (`chicken`) and eggs. `--last` counts back from the newest year. Use it or `--year`, not both.

- Quote the source's commodity name. Asking for lamb returns sheepmeat, which includes mutton.
- Every price is NZ dollars per tonne, a national average for the year, in that year's dollars.
- Raw milk is per tonne of milk. Do not present it as a payout per kilogram of milk solids.
- Pass on `meta.unit_conflict_at_source` when there is one. The source tags the prices "Millions" as well as "per tonne".
  The skill shows the published number and does not multiply it.
- For "last year", request the previous calendar year with `--year`. If unavailable, say so. The latest published
  year in `meta.latest_data` may be older. The source gives no publication date.
- For this week's schedule, saleyard or wool auction prices, use another skill.
- If `meta.partial` is true, `meta.warnings` names the commodity and year without a price.
- Quote the source link and `meta.retrieved_at` (UTC).

Exit codes: 2 bad input, 4 blocked, 5 source unavailable, 6 format changed. More in
[source notes](references/source-notes.md).

OECD's [terms, section 3](https://www.oecd.org/en/about/terms-conditions.html), allow copying and reuse of data, also
commercially, unless a third party's limits apply. Credit the OECD with the dataset name, link and retrieval date.
The service limits how many requests one address may send, so do not call it in a loop.
