# Source notes

- Primary owner: Pharmacy Council of New Zealand
- Primary source: https://pharmacycouncil.org.nz/search-register/
- Data licence: Pharmacy Council copyright, no open licence identified
- Declared outbound hosts: pharmacycouncil.org.nz, api2.pharmacycouncil.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public search widget uses GET requests under
https://api2.pharmacycouncil.org.nz/public_register/v1 for search with
query and lookup with id. It displays fullname and id as the search name
and registration number. Filter number searches exactly before lookup.
Fetch at most one detail record. Require the response ID and name to
match before reporting the displayed regdate, status, scopeofpractice and
conditions. The same public display includes quals and region. Return
those as qualifications and region when supplied. Exclude work addresses,
employer names and HPI. Interpret regdate as day/month/year. The widget omits blank
fields and presents the literal N/A when supplied.

No paging control, independent count or update cadence was identified.
Fixtures retain the response structure with synthetic entries and omit
unneeded fields. No register records are bundled.

On 27 December 2026 NZDT the public searches for Zzqxxyy and 99999999
returned the success envelope in tests/fixtures/empty.json. No detail
request follows it.

Search the original spelling first, then up to three distinct variants
after confirmed empty replies. These may include inserting an apostrophe
after initial O or replacing a dash with a space. Stop on the first
populated response. Reject changes to origin, endpoint or query. Allow
a trailing slash, equivalent query encoding and added utm_* tracking
parameters. A partial search names skipped
positions and registration numbers where readable. Repeated numbers are
ambiguous, so exclude all their occurrences. `skipped_count` counts
search rows. `skipped` also lists unreadable qualifications or region,
which are returned as null with the remaining verified details.
