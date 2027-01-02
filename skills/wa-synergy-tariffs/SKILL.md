---
name: wa-synergy-tariffs
description: "Look up Synergy electricity rates for Western Australian homes, including A1, Midday Saver, EV Add On and K1. Returns supply charges, usage bands and published hours. No bill estimates, eligibility assessment or other retailers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Synergy"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.synergy.net.au/Your-home/Energy-plans/Home-Plan-A1"
  thecolab.allowed_domains: "www.synergy.net.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Synergy home electricity rates

Read one WA home plan at a time for personal use. Synergy can refuse
cloud servers with HTTP 403. Run from a home connection if blocked.
From the skill folder run one of these commands.

```bash
python3 scripts/cli.py a1
python3 scripts/cli.py midday --json
python3 scripts/cli.py ev --json
python3 scripts/cli.py k1
```

- A1 is Home Plan, midday is Midday Saver, ev is Electric Vehicle Add On
  and K1 is Home Business Plan. Report the full table of supply and usage
  charges with the plan, effective date, retrieval time and source link.
- Prices include GST, in Australian cents per day or per kWh. A unit is
  one kWh. Preserve K1's daily tier wording, including its middle band.
- Keep the time-of-use schedule in `meta.daily_periods` separate from
  prices. Hours are WA local time (AWST, UTC+8 all year). The EV page
  lists Peak hours but labels one rate Standard home electricity charge.
  Do not assume that row is Peak. Include `meta.warning`.
- Coverage is the advertised rate table only. Other fees, reduced rates for
  additional homes, solar credits, meter requirements and eligibility are
  outside this lookup. Do not infer the customer's tariff or calculate bills.
- Exit 2 means invalid plan, 4 blocked or limited, 5 unavailable and 6
  changed, incomplete or potentially stale data.

© Synergy. The [website terms](https://www.synergy.net.au/UtilityLinks/Website-terms-and-conditions)
allow personal viewing, copying and printing. No commercial or improper use,
repackaging, sale or supply to others for those purposes. Public reproduction,
adaptation and distribution require specific written permission unless
allowed by law. Accuracy and currency are not guaranteed.

See [source notes](references/source-notes.md) for links and date checks.
