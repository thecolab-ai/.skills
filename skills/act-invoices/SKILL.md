---
name: act-invoices
description: "Search Australian Capital Territory government notifiable invoice payments by supplier, ABN or contract number. Returns published AUD amounts, invoice receipt and payment dates, agency codes and descriptions. Excludes total contract values and unreported spending."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/Government-and-Transparency/Notifiable-Invoices-Register/kzmf-7uhp"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT Government notifiable invoices

Find published invoice payments on the Australian Capital Territory's
[Notifiable Invoices Register](https://www.data.act.gov.au/Government-and-Transparency/Notifiable-Invoices-Register/kzmf-7uhp).

```bash
python3 skills/act-invoices/scripts/cli.py --contract RITM2605667 --limit 3
python3 skills/act-invoices/scripts/cli.py --contract RITM2605667 --limit 3 --offset 3 --json
python3 skills/act-invoices/scripts/cli.py --abn "64 086 174 781" --limit 2 --json
python3 skills/act-invoices/scripts/cli.py --supplier Telstra --limit 2 --json
```

Choose one filter. Supplier searches a literal part of the name. Contract
matches the full published reference. Both ignore case. ABN ignores spaces.
Use an ASCII fragment without wildcards. Follow `next_offset` with the same
filter until `paging_finished` is true. The default page size is 10, maximum
100. Results are ordered by payment date descending then portal row ID.

- Quote the supplier exactly as published, its ABN, reporting entity code,
  payment date and AUD amount. Some supplier fields contain descriptions.
  Flag `supplier_repeats_description` and avoid attributing payments by name
  alone. Null fields are unknown. Preserve negative amounts.
- ACT describes notifiable invoices as worth at least AUD 25,000. Individual
  payment amounts can differ. These rows exclude unreported spending. Never
  treat them as contract awards, contract values or proof of non-payment.
- Dates are calendar dates in the ACT. The source supplies no time of day.
  The register's latest payment date is `latest_data`. Compare it with the
  catalogue coverage label, which can lag. Retrieval time is UTC. The source
  publishes monthly and notes gaps in invoice receipt dates.

Credit ACT Government, Notifiable Invoices Register under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Results are
filtered, dates reformatted and repeated descriptions flagged. See
[source notes](references/source-notes.md).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live
page. `scripts/provenance.py` supplies the output format.

The ACT data portal’s robots.txt asks for one second between requests.
