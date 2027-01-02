---
name: dunedin-pool-prices
description: "Look up Dunedin City Council pool prices in New Zealand for swimming, slides, gym, season passes, hire and swim lessons, with concession notes. No live opening times, booking or eligibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Dunedin City Council"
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
  thecolab.source_url: "https://www.dunedin.govt.nz/services/fees-and-charges/aquatic-services"
  thecolab.allowed_domains: "www.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin pool prices

Read the [Dunedin City Council aquatic services schedule](https://www.dunedin.govt.nz/services/fees-and-charges/aquatic-services)
from this directory.

```bash
python3 scripts/cli.py --search "family swim"
python3 scripts/cli.py --search "half season" --json
python3 scripts/cli.py --json
```

Search first matches a phrase in a fee label or section. If that fails,
it tries all whole words across both, in any order. It also checks phrases
in the council notes. A notes-only match has zero fee rows and returns
the relevant text in `meta.matched_notes`.
Pool names appear in some headings only. Searching for a pool can miss
shared rates and include exclusions. Use the whole schedule to see all
rates. Te Puna o Whakaehu matches Whakaehu.

- Keep section and item together, including dates, units, restrictions
  and whether pool entry is included. Quote the price as printed in
  GST-inclusive NZD. Free means the council explicitly says Free.
- Include applicable notes on concession ID, family and child definitions,
  support people and swim teacher travel. This annual schedule does not
  confirm availability or individual eligibility. Check extra charges and
  conditions on the [council pool pages](https://www.dunedin.govt.nz/community-facilities/swimming-pools).
- Cite the council, source URL, fee period, page update (`latest_data`,
  New Zealand local offset) and UTC retrieval time. The skill checks the
  July to June fee year in Pacific/Auckland.
- One page. Report `returned` of `total` rows and name any skipped rows
  when partial. Invalid input or no match exits 2, access limits 4,
  network errors 5 and unverifiable or future schedules 6. Preserve warnings on old fee years.

[Dunedin City Council terms](https://www.dunedin.govt.nz/about-this-site)
say information may be used free upon request with acknowledgement.
Identify links as council pages. No framing. Third-party rights remain
with providers. No accuracy warranty. See [source notes](references/source-notes.md).
