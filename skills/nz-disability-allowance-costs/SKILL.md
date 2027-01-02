---
name: nz-disability-allowance-costs
description: "What Work and Income (WINZ/MSD) says Disability Allowance can and can't pay for, and the proof needed: equipment hire, mobility parking permits, taxis and Total Mobility, private car cents-per-kilometre rates, medical alarms, power and heating, medical fees, prescriptions, gardening, counselling, special foods. Use for \"does Disability Allowance cover...\" or \"what receipts do I need\". Returns the official policy text with its date. Not for the weekly maximum rate or income limits (use winz-rates-nz), applying, or deciding what one person can get."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://map.workandincome.govt.nz/map/income-support/extra-help/disability-allowance/index.html"
  thecolab.allowed_domains: "map.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Disability Allowance costs

Reads the Disability Allowance chapter of [MAP, Work and Income's public policy manual](https://map.workandincome.govt.nz/map/income-support/extra-help/disability-allowance/index.html).
This is the guidance staff follow. Run from this skill directory.

```bash
python3 scripts/cli.py topics
python3 scripts/cli.py topics --match alarm --json
python3 scripts/cli.py read "Rental equipment"
python3 scripts/cli.py read "Proof of transport costs" --section "private vehicle" --json
python3 scripts/cli.py read mobility-parking-permits-01 total-mobility-scheme-01 --json
```

`topics` lists every cost and evidence page now in the manual (`--all` adds the rest of
the chapter: income test, reviews, debt). `read` takes up to five titles or slugs and
returns the full text, tables and links. A name that fits several topics is an error that
lists their slugs.

| People say | Read |
|---|---|
| wheelchair or equipment hire | `rental-equipment-01` |
| buying equipment | `purchase-of-equipment-and-one-off-items-01` |
| mobility card, mobility permit | `mobility-parking-permits-01` |
| taxis, driving to appointments, mileage | `transport-disability-01`, `transport-personal-health-01`, `proof-of-transport-costs-01` |
| Total Mobility | `total-mobility-scheme-01` |
| medical alarm | `medical-alarms-01`, `proof-of-medical-alarms-costs-01` |
| what is not covered | `costs-not-included-01` |
| what proof is needed | `proof-of-costs-01`, then the topic's own page |

## Reporting the answer

- Keep every condition with the cost it belongs to: "and", "or", "must", exceptions and
  "not paid" sections. Hiring and buying equipment are different pages with different rules.
- Give the page link and `page_modified`, the day MSD last changed that page. It is not
  the date a rule or rate took effect.
- Car rates are cents per kilometre by engine size, printed with bands that overlap at
  1000 cc. Quote the bands as printed and do not multiply them out.
- The permit page gives no permit price. Ask the permit issuer.
- Do not say whether someone will get the allowance or how much. Send them to Work and Income.
- `lines` holds the text in order, with `[table 1]` where the first entry of `tables` sits.

`meta.partial` with `meta.failed` means some of the requested pages could not be read. A
`topics --match` with no hits searches titles only and is not proof that a cost is excluded.
Exit codes: 2 bad input, 4 blocked or rate-limited, 5 unavailable, 6 page changed or missing.

Reuse: [CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html),
attribute the Ministry of Social Development. Layout details are in [source notes](references/source-notes.md).
