---
name: nz-youth-service-providers
description: "Find which Youth Service provider covers a suburb, town or region in New Zealand and how to contact it. Youth Service (MSD) gives 16 to 19 year olds, including young parents, a youth coach: people on Youth Payment (YP) or Young Parent Payment (YPP), or not in education, employment or training (NEET). Gives areas covered, office address, phone, email, website and any limit such as NEET only. Not for payment rates or eligibility, applications, youth health or counselling services, or general job help."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "social-policy"
  thecolab.source_owner: "Ministry of Social Development"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.youthservice.govt.nz/find-your-nearest-provider"
  thecolab.allowed_domains: "www.youthservice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Youth Service providers

Local organisations that run Youth Service for the Ministry of Social Development (MSD), from the official
[provider page](https://www.youthservice.govt.nz/find-your-nearest-provider).

## Commands

```bash
python3 skills/nz-youth-service-providers/scripts/cli.py area "Glen Innes" --json
python3 skills/nz-youth-service-providers/scripts/cli.py providers --region Canterbury --json
python3 skills/nz-youth-service-providers/scripts/cli.py providers --search "Blue Light" --json
python3 skills/nz-youth-service-providers/scripts/cli.py regions --json
```

- `area NAME` finds providers that list a suburb or town as covered. Start here for "who covers ...".
- `providers` lists all providers, or those in one `--region`, or with `--search` words in the name, areas or address.
- `regions` lists the 15 regions with their number of providers.

An unknown region exits `2` and lists the regions. A place that no provider lists is a normal empty answer.

## Reading the answer

- `areas_covered` is where the provider works. `office_address` is only where its office is, often somewhere else: the
  provider for Glen Innes has its office in Papakura. `meta.office_only` names providers with an office in the place asked
  for that do not list it as covered.
- Areas are the source's own words. "Christchurch" finds only listings that say Christchurch, not every suburb, so use
  `providers --region` for a whole city.
- `matched_areas` shows which listed areas matched. A mark such as "(YP/YPP)" after an area limits it to those payments.
- `limits` repeats the source's wording: "NEET only" or "YP/YPP only". Always pass it on. No limit listed does not prove
  that a person qualifies.
- `meta.general_enquiries` is the national line for people unsure which provider to call. Give it when nothing matches.
- The source gives no dates for its listings, so say that details should be confirmed.

Do not decide whether someone is eligible.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. MSD licenses the content under
[CC BY 4.0](https://www.youthservice.govt.nz/ys/privacy-disclaimer-and-copyright), except logos and images: credit the
Ministry of Social Development. `meta.partial` is true when a listing could not be read, and `meta.skipped` names it.
Exit codes: `4` blocked, `5` source unavailable, `6` source changed. See `references/source-notes.md`. Check with
`scripts/smoke_test.py`.
