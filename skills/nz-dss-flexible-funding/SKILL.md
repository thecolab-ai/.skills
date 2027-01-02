---
name: nz-dss-flexible-funding
description: "Reads the current rules for disability flexible funding in New Zealand from Disability Support Services: which purchases need prior approval (equipment, overseas travel, therapies, items over the dollar limit), what each host support tier (1 to 4) means, what the funding can and cannot pay for, and the policy documents. Covers Individualised Funding (IF), Enhanced IF, Carer Support and hosted Enabling Good Lives budgets, and the separate Choice in Community Living rules. Use for 'can I use my IF funding for overseas travel' or 'what is tier 3 host support'. Does not decide approvals, tiers or eligibility, or give funding amounts for a person."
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
  thecolab.source_url: "https://www.disabilitysupport.govt.nz/disabled-people/flexible-funding"
  thecolab.allowed_domains: "www.disabilitysupport.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Disability Flexible Funding Rules

Read the flexible funding pages of [Disability Support Services](https://www.disabilitysupport.govt.nz/disabled-people/flexible-funding)
(DSS), part of the Ministry of Social Development. Run from this skill directory. Every command takes `--json`.

```sh
python3 scripts/cli.py approval
python3 scripts/cli.py tier
python3 scripts/cli.py tier 4 --json
python3 scripts/cli.py find "overseas travel" "domestic travel"
python3 scripts/cli.py choice
python3 scripts/cli.py policies purchasing
```

- `approval` quotes the prior approval sections of two pages, including what needs it, the dollar limits, who gives it, how each kind is
  decided, and which rules cover purchases made before 1 April 2026.
- `tier` lists the four levels of host support. `tier 4` adds what the person and the host must do.
- `find` searches the funding, tier and question pages. Give any of several words. Each matches from the start of a word.
- `choice` is Choice in Community Living, which has its own rules. The other commands do not apply to it.
- `policies` lists the operational policies with links to the Word and PDF files. The files themselves are not read.

## Reading the answer

- Ask which funding the person has. Carer Support has no host: its approvals come from the NASC or Enabling Good Lives site. Hosted
  funding is approved by the host.
- The dollar limit is for one-off items. Equipment, complementary therapies, overseas travel and early repeat purchases need prior
  approval at any price.
- The limit is $1,500 for most people and $500 at tier 4 on the day this was checked. Read it live each time: DSS says it may change.
- For something bought before 1 April 2026 the older Purchasing Rules apply, even if the claim comes later.
- A tier is about how much help the host gives. It does not change the amount of funding.
- Never say that a purchase is or will be approved. Quote the rule and name who decides.
- Each part has its `heading`, the headings above it in `under`, its page and `page_updated`. If two pages differ, show both with dates.
- A partial answer names the unread pages in `meta.skipped`. Report it. No match does not mean that something is allowed or refused.

For what DSS pays toward hearing aids, children's glasses and home modifications use `nz-dss-equipment-subsidies`.

## Terms

[CC BY 4.0](https://www.disabilitysupport.govt.nz/about-us/legal-disclaimer) unless a page says otherwise. Credit the Ministry of Social
Development. More detail is in [references/source-notes.md](references/source-notes.md). `scripts/smoke_test.py` checks the live site.
