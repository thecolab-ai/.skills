---
name: nz-noncompany-register-fees
description: "Look up New Zealand Companies Office fees and levies for registers other than companies: incorporated societies, limited partnerships, building societies, credit unions, friendly societies (and working men's clubs) and retirement villages. Use for \"how much to incorporate a society or club\", \"cost to restore a society to the register\", \"late filing penalty for a society\", \"limited partnership annual return fee\" or \"retirement village annual return fee by number of units\". Not for company incorporation, PPSR, charities, trusts or land title fees, and it does not add up a bill."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Companies Office, MBIE"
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
  thecolab.source_url: "https://www.companiesoffice.govt.nz/all-registers/"
  thecolab.allowed_domains: "www.companiesoffice.govt.nz, is-register.companiesoffice.govt.nz, lp-register.companiesoffice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ non-company register fees

Fees the Companies Office publishes for six registers, read from its own fee pages.

```bash
python3 scripts/cli.py fees incorporated-societies
python3 scripts/cli.py fees limited-partnerships --service "annual return" --json
python3 scripts/cli.py fees retirement-villages --service "annual return"
python3 scripts/cli.py fees --service "financial statements"
python3 scripts/cli.py registers
```

- Registers: `incorporated-societies`, `limited-partnerships`, `building-societies`, `credit-unions`,
  `friendly-societies`, `retirement-villages`. Name one when you can: all six take about 20 seconds.
- Amounts are New Zealand dollars. Quote `total_incl_gst`, and say it includes GST. `published` has every column as
  shown, including the separate FMA and XRB levies.
- `no_fee: true` is the source's own "No fee". An amount that is null was not published. Do not call it free.
- `penalty` rows are late filing amounts the Registrar **is able to** charge a society. The page does not state GST or
  whether it will be charged.
- Retirement village bands are printed as "Less than 34", "Between 35 and 84" and "More than 85". Exactly 34 and
  exactly 85 are not covered: say so and do not pick one.
- LINZ charges for retirement villages are extra to the Companies Office fee. Do not add up a bill: give the lines.
- `effective_from` is stated by some pages. `page_updated` is only when the page last changed, not when a fee began.
- If a register cannot be read, the answer is partial and names it.

Not covered: companies, financial service providers, PPSR, charities, charitable trusts and general LINZ fees
(`nz-linz-fees`).

Reuse: [CC BY 4.0](https://www.companiesoffice.govt.nz/about-us/copyright/), credit MBIE.
Page layouts and checks are in [source notes](references/source-notes.md).
