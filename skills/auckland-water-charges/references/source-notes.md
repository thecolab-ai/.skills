# Source notes

- Primary owner: Watercare Services Limited
- Primary source: https://www.watercare.co.nz/residents/accounts/how-residential-charges-work
- Data licence: © Watercare Services Limited. Commercial use needs permission.
- Declared outbound hosts: www.watercare.co.nz, assets.watercare.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Follow the single Current residential charges button. Only accept the
Watercare asset host. The main site permits crawling. The asset host
returned HTTP 403 for robots.txt so its crawler rules are unknown.

This reader handles the linearised PDF layout verified on the date above.
It joins the first page's compressed content streams, decodes the date
with the embedded character map and checks the service block, including
the units, GST and wastewater footnote. It does not interpret general PDFs.
The printed year pair and July effective date must agree with the NZ
financial period in progress (July through June). A new export format or
changed conditions may require a parser update. No older sheet is used.

All four service headings must be identifiable in order. A single
unverifiable charge is omitted with its service and basis recorded in
metadata. Two or more failures stop the lookup. A damaged wastewater
footnote also invalidates the associated volumetric rate.

Optional billing rules come from the residential page at `meta.directory_url`.
The fixed charge rule needs explicit occupancy and billing wording. Include
the published outdoor allowance only when the page and PDF agree on the
standard wastewater percentage and the two published shares add to 100%.
No percentage is derived.

Invalid input exits 2, access limits 4, network failures 5 and unverified
data 6. The test builds reduced streams using synthetic amounts and a
test character map. See SKILL.md for the source terms.
