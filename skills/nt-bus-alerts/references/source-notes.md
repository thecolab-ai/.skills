# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/driving/public-transport-cycling/public-buses/alerts-and-route-changes
- Data licence: NT Government copyright, see SKILL.md
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The separate [school listing](https://nt.gov.au/driving/public-transport-cycling/public-school-buses/alerts-and-route-changes)
uses the same introduction and contact markers. Each request reads one
page between those markers and excludes unrelated notices in the site
header. A region heading with no entries is named in the skipped items.
Both listings are unpaged. No update interval is promised.
Use only the calendar date of dcterms.modified as latest_data since
the source timestamp has no offset. It describes the whole page.

scripts/test_contract.py runs offline. The fixture uses trimmed structural
markup, example headings and factual date and region pairs. No published
notice text is bundled. scripts/smoke_test.py also checks the public page.
scripts/provenance.py supplies the common output envelopes.
