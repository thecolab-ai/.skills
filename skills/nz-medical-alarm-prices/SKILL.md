---
name: nz-medical-alarm-prices
description: "Weekly prices of medical alarms (personal or panic alarms, pendants for older or disabled people) in New Zealand from the suppliers accredited by MSD, for use with a Disability Allowance: ADT, VitalCall, Freedom and St John. Gives the in-home and anywhere alarm price per week, the price of an extra alarm at the same address, supplier phone, email and website, and Work and Income's published rules on what it pays for. Not for suppliers that are not accredited, purchase prices, product features, recommendations, or deciding whether someone qualifies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Work and Income, Ministry of Social Development"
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
  thecolab.source_url: "https://www.workandincome.govt.nz/eligibility/health-and-disability/medical-alarms"
  thecolab.allowed_domains: "www.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ medical alarm prices

Agreed weekly prices of MSD-accredited medical alarm suppliers, from Work and Income's
[medical alarms page](https://www.workandincome.govt.nz/eligibility/health-and-disability/medical-alarms).

## Commands

```bash
python3 skills/nz-medical-alarm-prices/scripts/cli.py prices --json
python3 skills/nz-medical-alarm-prices/scripts/cli.py prices --supplier "St John" --json
python3 skills/nz-medical-alarm-prices/scripts/cli.py prices --type anywhere --json
python3 skills/nz-medical-alarm-prices/scripts/cli.py rules --json
```

- `prices` gives one record per supplier with its contacts and prices. `--type` is `in-home` or `anywhere`.
- `rules` repeats what the page says about who can get help, what is and is not paid for, and how to apply.

An unknown supplier exits `2` and lists the accredited ones.

## Reading the answer

- Prices are New Zealand dollars per week. The page does not say whether GST is included.
- `one_alarm` is the price of a first alarm. `extra_alarm_same_address` is for a second person living at the same address,
  not the total for two. A price of `0.0` is real: the source lists the extra alarm at $0.00.
- `in-home` alarms work only inside the home. `anywhere` alarms also work outside it.
- When one person has an in-home alarm and the other an anywhere alarm, the source says the extra price may be different and
  gives no figure. Say so, and suggest asking the supplier.
- A `null` price means the source gave none that could be read. `meta.skipped` names it.
- `meta.latest_data` is the date Work and Income last updated the page. Quote it with the price.

Do not add prices up, name a best supplier, or say what someone will be paid. A Disability Allowance depends on the person.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. MSD licenses the content under
[CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html): credit the
Ministry of Social Development. Exit codes: `4` blocked, `5` source unavailable, `6` source changed. See
`references/source-notes.md`. Check with `scripts/smoke_test.py`.
