# Source notes

- Primary owner: Auckland Transport
- Primary source: https://at.govt.nz/driving-and-parking/find-parking/parking-in-central-auckland
- Data licence: © Auckland Transport. See usage conditions in SKILL.md.
- Declared outbound hosts: at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the titled page between Parking rates and Paying for parking, or
Car park features at Upper Queen Street. The parser reads both the
visible paragraphs and AT components that store text in escaped JSON
attributes. Keep the day, time, fee text and access conditions together.
Reject changed price thresholds, missing bands, missing operating or
address rows and unexpected titles. No pagination or dated price history
is published here. The CLI does not request the separate vacancy service.

The source is © Auckland Transport. The fixtures use the page structure
with synthetic rates, hours, addresses and notes.
