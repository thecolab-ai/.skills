---
name: nz-mighty-mobile
description: "Check New Zealand Mighty Mobile monthly and 365-day prepay plan prices, data speed limits, standard calls and texts and high-speed hotspot allowances. Excludes discounts, credit offers, roaming and coverage."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Mighty Ape Ltd"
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
  thecolab.source_url: "https://www.mightymobile.co.nz/"
  thecolab.allowed_domains: "www.mightymobile.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mighty Mobile New Zealand

Check the [prepay cards](https://www.mightymobile.co.nz/) and verify the
plan lineup against the [legal index](https://www.mightymobile.co.nz/legal).

```bash
python3 skills/nz-mighty-mobile/scripts/cli.py
python3 skills/nz-mighty-mobile/scripts/cli.py --period 365-day --json
```

Omit the period for both tabs or choose `monthly` or `365-day`.
Quote the NZD price for the full period with the plan name, source URL and
UTC retrieval time. Effective dates are unknown (`latest_data` is null).
Prices exclude credits, member rates and monthly equivalents. Preserve
any `offer_label` with the upfront amount. It flags the two-for-one badge
on the annual card. Eligibility, expiry and renewal terms are outside the
lookup. Never infer a per-person price. `video` is the provider's description.
Report `meta.skipped` and `meta.skipped_rows` when present across either tab.

Keep the data speed wording and hotspot condition. Max speed varies by
network and device. Starter uses the same data for tethering. On the other
plans use `hotspot_period` and `hotspot_after_cap` when supplied by the
card footnote, even on a 365-day plan. Check [prepay terms](https://www.mightymobile.co.nz/terms-and-conditions)
for reset timing. Avoid treating the hotspot figure as a yearly total.
Standard NZ and Australian calls and texts apply from NZ. Personal use
and fair use conditions apply. Auto-renew is enabled by default.

© Mighty Ape Ltd. No open licence identified. The service terms limit use
to personal mobile use. No commercial reuse rights assumed.
See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for the live pages.
