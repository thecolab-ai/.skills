---
name: nz-energy-safety-notices
description: "Check whether WorkSafe New Zealand has prohibited an electrical or gas product, such as a bathroom heater, charger, adaptor, RCD or gas oven, by brand, model number, product type or year. Also covers WorkSafe's urgent instructions, exemptions, withdrawn approvals and corrections, and which types of product need approval before sale (declared articles), with their definitions. Gives notice dates, WorkSafe's abstract and Gazette links. Does not cover consumer recalls, product approvals or certificates, or advice on whether a product is safe or legal."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "WorkSafe New Zealand"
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
  thecolab.source_url: "https://www.worksafe.govt.nz/laws-and-regulations/electricity-and-gas-gazette-notices/"
  thecolab.allowed_domains: "www.worksafe.govt.nz,gazette.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WorkSafe electricity and gas product notices

Run from the skill folder. Python 3.10+ standard library, no key. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py notices S2068 --json
python3 scripts/cli.py notices goldair heater
python3 scripts/cli.py notices --type "Prohibition notice" --year 2020 --limit 0
python3 scripts/cli.py declared charger --json
python3 scripts/cli.py declared --energy gas
```

- `notices [words]` reads WorkSafe's whole
  [register of electricity and gas Gazette notices](https://www.worksafe.govt.nz/laws-and-regulations/electricity-and-gas-gazette-notices/)
  and returns those whose title or abstract holds every word, newest first. Spaces, dashes and case do not matter
  (`LKK65` finds `LKK-65`), but a model number must be complete (`S206` does not find `S2068`).
  `--type` takes WorkSafe's notice types, `--year` the year of the notice.
- `declared [words]` returns the types of product that need approval before sale, with their legal definitions.
  `--energy electricity` or `--energy gas` reads one page only.
- `--limit` defaults to 20. Use `--limit 0` for all. Check `meta.truncated`.

## Reading the answer

- Try the brand, the model and the product type separately. With no complete match,
  `meta.other_notices_with_some_of_the_words` lists the nearest notices.
- **No match is not clearance.** Many notices describe a type of product, not a model, and about a quarter of the entries
  have no abstract. Never tell someone a product is approved, safe or legal because nothing was found.
- Quote the notice's own scope: import, sale, use or installation, serial numbers and dates differ. Report every matching
  notice. Corrections, withdrawals and "No 2" notices are separate entries, and some correct or replace others.
- WorkSafe does not say here whether a notice is still in force. Send people to the `gazette_url`.
- `latest_data` is the date of the newest notice in the register. It can be many months old: notices are rare.
- `meta.partial` means entries were skipped or not listed. Name them from `meta.skipped`, and do not call the answer complete.
- `declared` reproduces the 2016 list. Later additions are in `notices --type "Appliance and fitting notice"`.

For consumer recalls use a product recall skill, and for a notice's full text open the Gazette link.

Dates are New Zealand calendar dates. `retrieved_at` is UTC and `retrieved_at_nz` is New Zealand time.
Errors use exit codes 2 (input), 4 (blocked), 5 (unavailable) and 6 (page changed).

Terms: [WorkSafe copyright](https://www.worksafe.govt.nz/about-us/about-this-site/copyright/) allows free, accurate reproduction
with the source and copyright acknowledged. Credit WorkSafe New Zealand.

See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
