# Source notes

- Primary owner: Mackenzie District Council
- Primary source: https://www.mackenzie.govt.nz/council/fees-and-charges
- Far North District Council: https://www.fndc.govt.nz/Services/Property/rapid-numbers/Apply-for-a-RAPID-number
- Marlborough District Council: https://www.marlborough.govt.nz/services/property-addressing/rural-rapid
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
- Data licence: Council copyright. See [reuse terms](../SKILL.md).

Read only the RAPID Numbers schedule for Mackenzie, checking its fee
year and GST wording. Far North has an inline administration fee and two
statements on sourcing plates. Require their dates to agree. Read the
page update on both sites from dcterms.modified.

Marlborough publishes a GST-inclusive table and a separate shared
entrance condition. Its global alert timestamp does not date the fees.
No advertised refresh interval. No form endpoints or personal details.
A malformed row leaves other verified charges available. Missing shared
headers, stale fee year and network errors fail the lookup. Fixtures
use trimmed HTML with test amounts.

Marlborough’s robots.txt asks general crawlers to wait at least seven seconds between requests.
