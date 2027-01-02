---
name: nz-dss-equipment-subsidies
description: "Reads what Disability Support Services in New Zealand publishes that it pays toward hearing aids (Hearing Aid Subsidy Scheme), children's glasses (spectacle subsidy) and home modifications such as ramps, lifts and level-access showers: dollar amounts, GST wording, how often, age and card conditions, cost contributions, and the income and cash asset test. Use for 'how much is the hearing aid subsidy', 'help paying for my child's glasses' or 'will I be means tested for a ramp'. Does not decide eligibility, work out a payment, or cover ACC, Work and Income grants, wheelchairs or the fully funded hearing aid scheme."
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
  thecolab.source_url: "https://www.disabilitysupport.govt.nz/disabled-people/support-and-services/equipment-and-aids/childrens-spectacle-subsidy"
  thecolab.allowed_domains: "www.disabilitysupport.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Disability Equipment and Home Modification Funding

Read the amounts and conditions published by [Disability Support Services](https://www.disabilitysupport.govt.nz/) (DSS), part of the
Ministry of Social Development. Run from this skill directory. Every command takes `--json`.

```sh
python3 scripts/cli.py amounts hearing-aids
python3 scripts/cli.py amounts childrens-glasses --json
python3 scripts/cli.py amounts home-modifications cost-contributions income-test
python3 scripts/cli.py read income-test
python3 scripts/cli.py read hearing-aids repairs batteries
```

| Topic | Page |
|---|---|
| `hearing-aids` | Hearing Aid Subsidy Scheme for adults |
| `childrens-glasses` | Children's Spectacle Subsidy |
| `home-modifications` | what can and cannot be funded, and the kinds of funding |
| `cost-contributions` | when DSS pays part of the cost, and the ten steps |
| `income-test` | the income and cash asset test for home modifications |

- `amounts` gives each part of the pages that states a sum, in full, with its conditions. With no topic it reads all five pages.
- `read` gives one page in full, or only the parts that mention any of the words. Words match from their start.

## Reading the answer

- Give every figure with its own words: per hearing aid, a year, for frames only, a limit, or a point where a test starts.
- `amounts[].gst` is what the page says straight after that figure. Never assume GST for the others.
- Not every sum is a payment. $2,000 to $4,000 for hearing aids are shop prices. For home modifications, the figures are the cost above
  which DSS pays a contribution, the limit for access work such as ramps, and the cost above which an income and asset test is needed.
- The cost that starts the test includes earlier modifications funded since the person turned 16. Children under 16 are not tested.
- The hearing aid subsidy is one of two schemes. The Hearing Aid Funding Scheme has other rules and is not read here.
- The pages are old: check `page_updated` and pass on the warning when a page has not changed for more than a year.
- Do not add up or work out a payment, and do not say someone qualifies. Point to their audiologist, optometrist or housing assessor.
- A partial answer names the unread pages in `meta.skipped`. Report it.

For using flexible funding to buy equipment use `nz-dss-flexible-funding`. For Work and Income payments use `winz-rates-nz`.

## Terms

[CC BY 4.0](https://www.disabilitysupport.govt.nz/about-us/legal-disclaimer) unless a page says otherwise. Credit the Ministry of Social
Development. More detail is in [references/source-notes.md](references/source-notes.md). `scripts/smoke_test.py` checks the live site.
