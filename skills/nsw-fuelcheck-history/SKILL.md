---
name: nsw-fuelcheck-history
description: "Read historical NSW FuelCheck service station price updates in Australian cents per litre for a postcode and fuel code in a published monthly XLSX or CSV file. Use for petrol and diesel price history in New South Wales, Australia. Excludes live prices, daily carry-forwards and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "NSW Fair Trading"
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
  thecolab.source_url: "https://www.data.nsw.gov.au/data/dataset/fuel-check"
  thecolab.allowed_domains: "www.data.nsw.gov.au,data.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW FuelCheck history

Use `scripts/cli.py` for one calendar month, four-digit postcode and fuel.
A lookup downloads and scans the full monthly file, typically several MB.

```bash
python3 skills/nsw-fuelcheck-history/scripts/cli.py 2026-11 2161 --json
python3 skills/nsw-fuelcheck-history/scripts/cli.py 2026-10 2077 --fuel PDL
```

- Default fuel is U91. Other codes are P95, P98, E10, E85, LPG, DL, PDL and B20.
  Return readable matching updates in chronological order. Multiple
  updates for the same station on one day are possible.
- If meta.partial is true, report the result as incomplete. Give
  meta.skipped_count and the file row numbers in meta.skipped_rows.
  The latest timestamp then covers only the readable matches.
- Quote the station, address, fuel code, price in Australian cents per litre
  and price_updated. The file supplies no time zone. Leave the displayed
  clock time unconverted, including around daylight saving changes.
  The latest matching update is meta.latest_data. Retrieval time is UTC.
- These files cannot establish current prices, availability, how long a
  price applied or a price for a missing day. Empty results are unknown.
  Check meta.file_format for XLSX or CSV. Older layouts can be unavailable. See [source notes](references/source-notes.md).

## Attribution and checks

Credit NSW Fair Trading via [Data.NSW FuelCheck](https://www.data.nsw.gov.au/data/dataset/fuel-check).
The dataset states [Creative Commons Attribution Share-Alike](https://www.opendefinition.org/licenses/cc-by-sa).
Attribute the source and share adaptations alike. The fixture trims the
September 2026 report banner and November 2026 prices to selected cells
and repackages them as JSON under
the same data terms. The code licence applies separately.
robots.txt disallows automated access to this path for some crawlers including
GPTBot. Check that your use is allowed.

Run `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py`
for fixtures and one live lookup. `scripts/provenance.py` formats results.
