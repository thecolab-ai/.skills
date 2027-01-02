---
name: hamilton-tauranga-parking
description: "Check Hamilton and Tauranga council parking charges in New Zealand. Look up central city on-street time bands, all-day areas, off-street car parks, free windows, weekend rates and daily maximums. No cost calculations, live spaces, airport parking, permits or fines."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty"
  thecolab.category: "transport"
  thecolab.source_owner: "Hamilton City Council and Tauranga City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.tauranga.govt.nz/council/fees-and-charges/parking-fees"
  thecolab.allowed_domains: "www.tauranga.govt.nz,hamilton.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton and Tauranga parking

Read the councils’ published central-city casual parking schedules. Each command reads one page. Leave at least five seconds between calls to the same site.

```sh
python3 scripts/cli.py hamilton
python3 scripts/cli.py tauranga --json
```

- **Hamilton** lists hourly and all-day street charges, the streets and six car park schedules. Keep each location and day with its rates, operating times and maximum stay. The page has a revision date only. Rates may be stale. Include the payment method qualifications from the council’s surcharge FAQ when relevant.
- **Garden Place** has a separate overnight schedule. Quote the whole-stay restriction and both the operating and overnight entry hours. The page has shown a 12.30am closing time and a 12.30pm entry cutoff. Keep any conflict explicit and do not infer a corrected time.
- **Tauranga** lists off-street daily maximums, on-street CBD and Expanded bands and two buildings. Keep the 20-minute rule, area-specific exceptions, free periods and charge variation note. The page states GST is included unless otherwise specified.
- Report NZD, Pacific/Auckland time, the source date with its meaning and UTC retrieval time. JSON `results` holds one section per schedule with `columns`, `rows` and `notes`. Repeat `meta.warnings` with the rates. For partial results give `skipped_count` and the charges named in `skipped`. Leave their prices unknown. Do not price a stay or infer a spot is available. The lookup excludes monthly leases, permits, infringements and airport car parks.

## Rights and checks

The [Hamilton terms](https://hamilton.govt.nz/terms-of-use) and [Tauranga terms](https://www.tauranga.govt.nz/terms-of-use) allow personal, informational and non-commercial use only. Credit © Hamilton City Council or © Tauranga City Council and link to the source. Reproduce accurately and avoid misleading or derogatory use. Tauranga requires written permission to reproduce, reformat or frame the material on another site. Third-party rights and logos are separate. The code licence does not cover the data.

See [source notes](references/source-notes.md) for parsing and errors. JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

[Hamilton robots.txt](https://hamilton.govt.nz/robots.txt) sets a five-second
crawl delay. Wait at least five seconds between Hamilton requests. Search
and AI input are allowed, training and fine-tuning are prohibited
(`search=yes, ai-train=no, ai-input=yes`). Named bots and HTTP clients
including python-requests, Wget and Scrapy are disallowed sitewide.

Hamilton’s robots.txt excludes Bytespider and AI training and asks for five seconds between requests.
