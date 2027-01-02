---
name: nz-resident-parking-permits
description: "Read New Zealand resident parking permit fees and periods in Dunedin and Auckland, including annual Auckland zone renewal dates. No street checks, eligibility assessments, availability or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,otago"
  thecolab.category: "transport"
  thecolab.source_owner: "Dunedin City Council and Auckland Transport"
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
  thecolab.source_url: "https://www.dunedin.govt.nz/services/parking/parking-permits/residents-parking"
  thecolab.allowed_domains: "www.dunedin.govt.nz,at.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Resident parking permits

Read the published residential parking fees for Dunedin or Auckland.
Run from this directory. All lookups accept `--json`.

```bash
python3 scripts/cli.py dunedin
python3 scripts/cli.py auckland --json
python3 scripts/cli.py auckland --zone "Eden Terrace" --json
```

- Dunedin may refuse cloud servers with HTTP 403. If that happens, run
  the Dunedin lookup from a home connection.
- Dunedin lists the current July–June fee year including GST. Keep each
  application window and duration with its charge. The conditions mention a
  July–December option without a separate price in the table. Do not infer
  that price. Preserve the payment terms, negative refund and refund deadline.
- Auckland Council manages this service. Auckland Transport publishes a
  flat application fee, the zone directory and annual renewal dates. The
  fee covers the period to zone renewal. GST and the start date of the
  price are unspecified. Use a full name from `meta.zones` with `--zone`
  to read that zone's day and month. St., Saint and Mt are accepted.
  Do not infer a year or roll the date forward. A zone can cover only
  part of a street. Quote `permit_application_notes` with `zone_updated`
  as statements on the zone page. Live availability is unknown.
- Quote `charge`, `fee_nzd`, `condition` and `meta.conditions` together.
  Cite publisher, copyright, source URL, page update, time of retrieval
  (UTC) and NZD. Dates use Pacific/Auckland. `latest_data` is the Dunedin
  fee year or Auckland page update. Include `zone_url` and `zone_updated`
  for a zone date.
- Report `returned` of `total` fees and listed zones of `zone_total`.
  If `partial`, name and count `skipped`. A missing date or price is
  unknown. Each page is unpaged. No address checks, permit availability,
  eligibility decisions, applications, coupons or hourly parking rates.

## Reuse

[Dunedin City Council](https://www.dunedin.govt.nz/about-this-site)
permits free use upon request with source status acknowledged. Identify
council links clearly, avoid framing and respect third-party rights.

[Auckland Transport terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit service lookups to personal and domestic purposes.
[Copyright](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement)
allows personal non-commercial use. Reproduce accurately, acknowledge
the source and copyright and avoid derogatory or misleading use.

See [source notes](references/source-notes.md).

Dunedin City Council’s robots.txt excludes query strings and internal paths, which this lookup avoids.

If several zones match, meta.renewals lists each matching zone and its renewal details.

A blank Auckland zone directory exits 6 with `--zone`. Without it, the verified citywide fee remains available with a partial-result warning. A skipped zone that could be the requested one causes exit 6.
