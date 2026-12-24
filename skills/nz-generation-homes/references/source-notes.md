# Source notes

- Primary owner: Generation Homes
- Primary source: https://www.generation.co.nz/house-and-land-packages
- Data licence: © Generation Homes. No open licence identified.
- Declared outbound hosts: www.generation.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Search reads the regional sitemap index and one houseAndLandPackages URL
set with a five-second pause. These are the regional indexes listed in
robots.txt. No images, forms or interactive pagination. Show reads one
canonical package and checks both displays of the room counts, area and
price. Unrecognised prices or missing lot measurements fail closed.
No fixed update cadence. Fixtures trim the Canterbury index, two links
and factual fields from a package page. No descriptions or contact data.

An intact regional sitemap with no links exits 0 with no results.
Exit 2 invalid or unmatched query, 4 blocked, 5 unavailable, 6 changed
or inconsistent source. scripts/test_contract.py runs offline.
scripts/smoke_test.py reads the Canterbury sitemap.

The site’s robots.txt asks for at least two seconds between requests.
