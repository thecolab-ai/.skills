# Source notes

- Primary owner: Australian Financial Security Authority
- Primary source: https://services.afsa.gov.au/insolvency-dashboard/practitioner/public/registered-trustee/search
- Data licence: © Commonwealth of Australia, CC BY 4.0 except the Coat of Arms and where otherwise noted.
- Declared outbound hosts: services.afsa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public directory uses DataTables GET requests to the register's
`search/draw` endpoint. Request its largest offered page (1,000) once,
with blank server filters. Require draw 1, equal total and filtered counts
and the entire page. The endpoint gives no consistent snapshot guarantee
between requests, so an overflow is an error.

Map name, number, firmName and primaryOperatingDistrict to the visible
table headings. The number is also the profile path identifier. Use
registrationStatus and firstRegisteredDate as shown on the public
profiles. The currentlyPractising flag can be true even for a suspended
entry. It is ignored. Never copy addresses, contacts, underlying identifiers
or case information. No register-wide update date or cadence verified.
The fixture follows the trimmed wire format with invented values.

The directory footer and general website state different reuse conditions.
Consult the links in SKILL.md before sharing. Only the public trustee
directory is queried. No account or personal insolvency search.
