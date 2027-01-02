---
name: nz-st-john-ambulance-fees
description: "Look up New Zealand emergency ambulance charges from Hato Hone St John, including published ACC and visitor conditions, area exclusions and annual membership fees. No personal bills, eligibility decisions, dispatch or Wellington Free Ambulance rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Hato Hone St John"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.stjohn.org.nz/what-we-do/st-john-ambulance-services/about-emergency-ambulance-services/ambulance-charges-explained/"
  thecolab.allowed_domains: "www.stjohn.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hato Hone St John ambulance fees

Run from the skill directory. Each command reads a single public NZ page.

    python3 scripts/cli.py charges
    python3 scripts/cli.py membership --json

Both commands accept `--json`. Keep the source link, UTC retrieval time,
NZD amounts, context, conditions and exclusions together. Quote prices
as published. No inference about eligibility, dispatch, reimbursement,
personal bills or medical treatment. No payments or enrolment.

- [Charges](https://www.stjohn.org.nz/what-we-do/st-john-ambulance-services/about-emergency-ambulance-services/ambulance-charges-explained/)
  covers emergency treatment or transport, the ACC timing condition,
  member exceptions and the separate visitor fee. The patient groups
  listed at the start apply to the part charge. Keep the overseas
  row's funding condition with that row. Wellington and the Wairarapa
  have another provider. A null amount for “No charge” preserves the
  published label. The change notice in `meta.conditions` gives the previous
  and new part charges. Quote the applicable effective date with the new
  amount. Travel insurance and payment instructions are excluded.
- [Membership FAQ](https://www.stjohn.org.nz/support-us/ambulance-membership2/questions/)
  gives GST-inclusive yearly prices and the FAQ's exclusions. Retain the
  household size and address conditions. Check `meta.conditions` for the
  FAQ distinction between rest homes, businesses and independent living.
  Membership does not guarantee dispatch. The FAQ describes Medical Alarm customers as ineligible,
  while the [membership terms](https://buy.stjohn.org.nz/ambulance-membership-join-renew/ambulance-membership-terms-conditions/)
  discuss other payers and suitability in section 4.3. Accident wording
  also varies across sections 3.1 and 4.2. Do not resolve coverage.
- `meta.latest_data` is the part charge or annual fee effective date in
  New Zealand local time. No page revision date or visitor effective date
  is given. Report any skipped items and partial coverage. Counts include
  missing expected fees. A page may retain old prices.

Hato Hone St John's [policies](https://www.stjohn.org.nz/shop/terms-conditions-and-policies/)
link terms for particular services including ambulance membership.
No open licence for the page text was identified. Check permission for
reuse. See [source notes](references/source-notes.md).
