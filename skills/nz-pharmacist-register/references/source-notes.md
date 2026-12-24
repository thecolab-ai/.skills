# Source notes

- Primary owner: Pharmacy Council of New Zealand
- Primary source: https://pharmacycouncil.org.nz/search-register/
- Data licence: Pharmacy Council copyright, no open licence identified
- Declared outbound hosts: pharmacycouncil.org.nz, api2.pharmacycouncil.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public search widget uses GET requests under
https://api2.pharmacycouncil.org.nz/public_register/v1 for search with
query and lookup with id. It displays fullname and id as the search name
and registration number. Filter number searches exactly before lookup.
Fetch at most one detail record. Require the response ID and name to
match before reporting the displayed regdate, status, scopeofpractice and
conditions. Interpret regdate as day/month/year. The widget omits blank
fields and presents the literal N/A when supplied.

No paging control, independent count or update cadence was identified.
Fixtures retain the response structure with synthetic entries and omit
unneeded fields. No register records are bundled.
