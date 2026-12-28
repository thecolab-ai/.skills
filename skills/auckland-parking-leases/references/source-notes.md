# Source notes

- Primary owner: Auckland Transport
- Primary source: https://at.govt.nz/driving-and-parking/monthly-parking-leases/lease-car-park-locations
- Data licence: © Auckland Transport. Personal, non-commercial use only.
- Declared outbound hosts: at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public page indexes lease locations by area. Match each anchor to its area and detail heading before filtering.
A missing detail block leaves other indexed sites searchable. Keep each price
paragraph intact. A closure without a price block returns null options.
A location missing from both index and detail cannot be detected.

The last updated date applies to the whole page. No regular update interval
is given. Reject inconsistent or future dates. Warn when the page is over 365 days old. Individual price effective dates are unknown.
See SKILL.md for the source terms. The fixture retains reduced markup with
synthetic entries. No availability form or account is accessed.

A verified empty listing exits 0. No lease car parks listed. Space availability unknown.
