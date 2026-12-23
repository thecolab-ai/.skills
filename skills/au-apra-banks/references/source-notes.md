# Source notes

- Primary owner: Australian Prudential Regulation Authority
- Primary source: https://www.apra.gov.au/financial-claims-scheme/banks-building-societies-and-credit-unions/list-authorised-deposit-taking
- Data licence: CC BY 4.0 with exceptions (https://www.apra.gov.au/copyright)
- Declared outbound hosts: www.apra.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

© Australian Prudential Regulation Authority 2024. The fixture trims the
linked list to six entries and removes list IDs. See the skill for exceptions.

One HTML GET, without login or paging. Read the update sentence immediately
before the list and require a closed, two-level list in the same container.
No fixed update cadence is assumed. The 90-day age warning uses the
Australia/Sydney calendar and is a local check. APRA publishes no total
against which to verify omissions in an otherwise well-formed list.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
fixture plus one live page. JSON failures include an error and empty results.
Exit 2 indicates invalid input or no match, 3 missing time zone data,
4 refusal or throttling, 5 network failure and 6 changed or incomplete markup.
