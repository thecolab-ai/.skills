---
name: nz-business-registers
description: "Look up New Zealand's Financial Service Providers Register (FSPR) and Incorporated Societies Register. Use for \"is this company a registered financial service provider\", \"which dispute resolution scheme covers them\", \"is this financial adviser licensed\", \"did our tennis club re-register under the 2022 Act\" or \"who are the officers of this society\". Gives status, dates, services, licences, dispute scheme, former names and, on request, society officers. Not for limited companies, directors or shareholders (companies-office-nz), charities, or advice on whether a provider is safe to use."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Companies Office"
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
  thecolab.source_url: "https://fsp-app.companiesoffice.govt.nz/orp-master/service/create.html?targetAppCode=orp-master&service=registerItemSearch"
  thecolab.allowed_domains: "fsp-app.companiesoffice.govt.nz, app.businessregisters.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ business registers

Live lookups on two public registers, one record or one page of results at a time.

## Commands

```bash
python3 skills/nz-business-registers/scripts/cli.py fsp-search "sharesies"
python3 skills/nz-business-registers/scripts/cli.py fsp-get FSP550746 --json
python3 skills/nz-business-registers/scripts/cli.py society-search "tennis club" --status registered --page 2
python3 skills/nz-business-registers/scripts/cli.py society-get 227038
python3 skills/nz-business-registers/scripts/cli.py society-get 227038 --officers --json
```

- Search first, then `get` by register number. An NZBN also works, unless it has more than one registration.
- Searches return 50 a page. `meta.total` is the register's own count; `next_page` means there is more.
- `--status` for societies: `registered`, `external-administration`, `dissolved` or `removed`.
- Allow 5 to 15 seconds: each record takes several page loads, with a pause between them.

## Answering

- **Match the number, not just the name.** Similar names are common, and one organisation can have an old, deregistered
  entry beside a current one.
- `services` are current. `past_services` have ended, been replaced or expired.
- A service with `status: Licensed` has a licence from the authority shown. Services without a status are registrations only.
- **Being registered is not a licence or an endorsement.** Say so when someone asks if a provider is legitimate, and
  point to `fma-nz` for warnings.
- For re-registration, use `reregistered` and `act`. A society with `act: 1908` has no re-registration date shown.
- "No match" means only that this register has nothing under that name.
- People can be registered as financial service providers. A name match alone does not prove it is the same person.
- Street addresses are left out because many are homes; `town` helps tell similar names apart.

## Not covered

Limited companies (`companies-office-nz`), NZBN details (`nzbn-register`), charities, limited partnerships, filed
documents, and searches by officer or address.

## Terms

- Companies Office site content is
  [CC BY 4.0](https://www.companiesoffice.govt.nz/about-us/copyright). The
  [FSPR terms](https://fsp-register.companiesoffice.govt.nz/about/terms-and-conditions) and
  [business register terms](https://www.companiesoffice.govt.nz/all-registers/business-registers-terms-and-conditions)
  bar unlawful or unintended use; no ban on automated reading was found on 22 December 2026.
- robots.txt on both search sites restricts only Googlebot. Don't use this to copy a register in bulk.

## Resources

- `scripts/cli.py`, `scripts/registers.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — page flow, fields and traps
