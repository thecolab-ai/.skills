---
name: nz-mp-office-leases
description: "Look up which New Zealand MPs rent their electorate or community office from a related landlord (themselves, family, a trust or company they are connected to, or their party), and the monthly rent paid beside the independent market assessment, as disclosed by Parliament each year since 2022. Use for 'which MPs rent offices from their own party', 'what rent does an MP pay for their electorate office', or by address or town. Covers related-party leases only, not every MP's office, MPs' homes, travel or the register of pecuniary interests."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Parliament"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.parliament.nz/en/mps-and-electorates/member-eco-lease-disclosures/"
  thecolab.allowed_domains: "www.parliament.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MPs' offices leased from related parties

Parliament publishes one [disclosure](https://www.parliament.nz/en/mps-and-electorates/member-eco-lease-disclosures/)
for each reporting date covering electorate and community offices whose landlord is related to the member.
`scripts/cli.py` returns the table as printed.

```sh
python3 skills/nz-mp-office-leases/scripts/cli.py list --json
python3 skills/nz-mp-office-leases/scripts/cli.py list --as-at 2025-06-30
python3 skills/nz-mp-office-leases/scripts/cli.py member Goldsmith --all --json
python3 skills/nz-mp-office-leases/scripts/cli.py office "New Plymouth"
python3 skills/nz-mp-office-leases/scripts/cli.py years
```

- Without `--as-at` the newest disclosure is used. `--all` searches every one. `years` lists the dates.
- `member` allows for spelling that changes between years, such as McLeod and MacLeod.
- No match is an empty answer. It means no related-party lease was disclosed, not that the MP has no office.

## Reading the answer

- Rents are NZD a month **as at** the disclosure date (`as_at`). They are not current rents.
- `relationship_code` comes with Parliament's own definition. Quote that, and do not guess which
  relative, trust or company is meant: the source does not say.
- `market_assessment_per_month: null` means that no figure was published. `market_assessment_note`
  gives the reason, such as a valuation still being requested.
- Several members can share one address and each pay a part, so compare members with care.
- The disclosure exists to show that related landlords are not overpaid. Being listed is not evidence
  of wrongdoing. Report the two printed figures without a verdict.
- `record: "declaration not received"` (2022 only) is a member who had not yet returned the form. It
  says nothing about whether the landlord was related.
- If `partial` is true, `skipped` names the rows that could not be read.

Terms: [CC BY 4.0](https://www.parliament.nz/Copyright). Credit Parliamentary Service, link to the
[licence](https://creativecommons.org/licenses/by/4.0/) and indicate changes. More in [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
