---
name: nz-customs-location-codes
description: "Look up the New Zealand Customs Location of Goods codes used in Trade Single Window entries: which TF (transitional facility), CCA or port code a freight depot, container yard, airport or port uses, whose premises a code such as 2740 or NZAKL is, and whether it gets delivery notifications by email, messaging or not at all. Covers approved premises nationwide with address and city. Not for supplier codes, client codes, vessel names, tariff codes or cargo tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "trade"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/business/trade-single-window-tsw/location-of-goods-codes"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs location of goods codes

Reads the current Location of Goods workbook that Customs links from its Trade Single
Window (TSW) page. Each record is one approved premises.

```bash
python3 skills/nz-customs-location-codes/scripts/cli.py find "ports of auckland"
python3 skills/nz-customs-location-codes/scripts/cli.py find --code NZAKL --json
python3 skills/nz-customs-location-codes/scripts/cli.py find --city Tauranga --notification messaging
python3 skills/nz-customs-location-codes/scripts/cli.py cities --json
```

- `find WORDS` looks in the premises name and address. Every word must start a word there.
- `--code` is an exact match on either code column. Codes are text: keep the letters and
  any leading zeros.
- `--city` and `--notification` must be values in the workbook. Anything else is an error
  that lists the published ones. `--notification` takes the first words of a value.
- `--limit` is 50 by default. `meta.total` counts every match and `meta.truncated` says
  whether some were left out.

## Reading the answer

- `tf_or_port_authority_code` and `cca_or_port_code` are the workbook's two code columns.
  Customs says either premises code can go in the Location of Goods field.
- One code can belong to several premises, for example different berths or operators on one
  port. All of them are returned. Give every match, with its name, and do not pick one.
- `notification` is the published wording. "Not set up to receive TSW delivery
  notifications" is a statement about electronic notices, not about approval.
- `city` is as published, so the same city can appear in capitals and in mixed case. The
  `--city` filter ignores case.
- No match means the premises is not in this edition of the list. It does not show that the
  premises is unapproved.
- `latest_data` is the as-at date printed in the workbook.

Do not say which code a shipment should use. See `references/source-notes.md` for the
workbook layout.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.
