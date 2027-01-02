---
name: nz-dog-registration-fees
description: "Check New Zealand dog registration fees by dog class and late payment conditions for Upper Hutt, Whangārei and Horowhenua. No other councils, owner records, bills or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui,wellington"
  thecolab.category: "government"
  thecolab.source_owner: "Upper Hutt City Council, Whangārei District Council and Horowhenua District Council"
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
  thecolab.source_url: "https://www.upperhutt.govt.nz/council/fees-and-charges/Animal-management"
  thecolab.allowed_domains: "www.upperhutt.govt.nz,www.wdc.govt.nz,www.horowhenua.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dog registration fees

Look up one council's published registration charges for personal, non-commercial use.

```bash
python3 scripts/cli.py upper-hutt
python3 scripts/cli.py whangarei --json
python3 scripts/cli.py horowhenua --json
```

Choose the council explicitly. Quoted "Upper Hutt" and Whangārei also work.
Report the dog class, NZD amounts, payment dates and conditions together.
A class listing does not establish eligibility or the amount due. Never work out a bill.

- Upper Hutt lists both payment columns even for responsible owners. Always mention the SO/SN class change after July when quoting those rows.
- Whangārei lists a pro rata condition for puppies and no fixed puppy price.
- Horowhenua publishes one fee column plus a late penalty rule and a card payment charge. Keep any age conditions in the class text.

JSON returns the full registration table. `meta.total` counts dog classes.
Read `early` and `late` in the order of `meta.fee_headings`, or `fee` for one column.
If `meta.partial` is true, report the named unknown fields. A null amount never means free.
Keep `meta.conditions`, including GST details. Cite the council, `source_url`, July–June
`latest_data` year (Pacific/Auckland) and UTC `retrieved_at`. Report the published year and preserve the warning if it has ended or has not yet started.
Last revision time unknown. Councils may revise fees. Excludes impounding and unrelated charges.
See [source notes](references/source-notes.md).

## Reuse

- [Upper Hutt terms](https://www.upperhutt.govt.nz/site-footer/Sub-Footer-Links/Terms-and-conditions/Terms-and-conditions) permit personal, informational, non-commercial use of council content only. Third-party material is excluded.
- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.

The council robots.txt files checked for Upper Hutt, Whangārei and Horowhenua exclude other paths and set no delay for these fee pages.
