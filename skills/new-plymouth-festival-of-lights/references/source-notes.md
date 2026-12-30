# Source notes

- Primary owner: New Plymouth District Council
- Primary source: https://www.festivaloflights.nz/summer/about/
- Data licence: © TSB Festival of Lights. No open licence identified.
- Declared outbound hosts: www.festivaloflights.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The About heading gives the first and last calendar dates. The end date
is latest_data. Individual publication dates and update cadence are unknown.
No cache. Check the visitor FAQ and Free Festival Bus pages against their
duplicate mobile and desktop sections. The bus prints day and month only,
so require both to agree with the About dates. Preserve the overnight
parking closure, service dog exception and holiday exclusions.

The optional cost lookup reads the admission paragraph on About. The
accessibility lookup checks both copies of the mobility information and
verifies the service dates against the summer dates. Keep the general
access restrictions with service details. No booking links are fetched.

No map downloads, programme requests or bookings. Fixtures use the original
section structure with short substitute text. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live check. Invalid input exits 2,
blocked or limited 4, network failure 5 and unverifiable data 6.
