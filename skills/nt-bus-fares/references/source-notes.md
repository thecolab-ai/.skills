# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/driving/public-transport-cycling/public-buses/fares
- Data licence: NT Government copyright. Limited reuse, see SKILL.md.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One unpaged government fare announcement. The start date in the heading
must match the notice and follow the last free service date. Read the
price and duration from the new fare section and check them against the
paying section. Extract the passenger and payment lists under their own
headings, retaining conditions and the separate group travel section.
Split the tap section at its missed tap-off subheading. Check the duration
against the fare period. Keep compliance text separate so free passenger
exceptions accompany the payment rules. Data collection is outside this lookup.
The date part of dcterms.modified is latest_data. Update frequency unknown.

The fixture uses factual values, trimmed list markup and illustrative
prose. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live check. scripts/provenance.py supplies the common envelopes.

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
