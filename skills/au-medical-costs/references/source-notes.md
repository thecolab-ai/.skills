# Source notes

- Primary owner: Australian Government Department of Health, Disability and Ageing
- Primary source: https://medicalcostsfinder.health.gov.au/
- Data licence: © Commonwealth of Australia. Non-commercial personal or internal use only.
- Declared outbound hosts: medicalcostsfinder.health.gov.au, www.health.gov.au (disclaimer link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The first-party service page loads a GET from
`/api/search-service/?id=...` without a postcode or specialty. The site
maps fee50Percentile and oop50Percentile to typical fees and patient
payments, noGapPercent to the in-hospital no-gap share, and
bulkBilledPercent to the out-of-hospital bulk-billed share. The comparison
table shows a dash for a missing jurisdiction. Only the national aggregate
supplies oop10Percentile and oop90Percentile. Report these as AUD when
present and consistent with the median. An empty percentile object means
neither field was supplied. Invalid values are unknown. Conflicting
same-period state rows are all counted as skipped. Neither the separate
anaesthesia block nor the patient journey is included here.

The [data sources and disclaimer](https://medicalcostsfinder.health.gov.au/disclaimer/)
explain coverage, rounding and the limitations of these figures.
The [copyright notice](https://www.health.gov.au/using-our-websites/copyright)
restricts reuse. The cost examples use invented identifiers and numbers. The trimmed
`unknown-service.json` records the public H999999 response on 26 December
2026. Q999999 returned the same fields with its own ID. Both returned
HTTP 200 with an N/A name, empty service ID, false fee flags and null
aggregate fees. The complete missing-service response for the requested ID returns exit 0 with no rows. The name alone cannot establish a miss.

The department’s robots.txt applies to www.health.gov.au, a different host from the Medical Costs Finder API.
