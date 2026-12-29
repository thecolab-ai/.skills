# Source notes

- Primary owner: Geoscience Australia
- Primary source: https://services.ga.gov.au/gis/rest/services/AustralianOperatingMines/MapServer
- Data licence: © Commonwealth of Australia (Geoscience Australia). CC BY 4.0, https://creativecommons.org/licenses/by/4.0/
- Declared outbound hosts: services.ga.gov.au, creativecommons.org and doi.org (licence and citation only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Query MapServer layers 0 (operating), 1 (developing) and 2 (care and
maintenance). For each requested layer check the full set of object IDs
against one ordered feature query with outSR=4326. Reject transfer limits,
missing or repeated IDs, mismatched spatial reference and mixed editions.
Use projected point geometry in longitude, latitude order. The original
latitude and longitude attributes are outside the output contract.

latest_data is the edition year from the per-feature source field.
Reject future editions and flag maps over two calendar years old. This local
check cannot confirm the status of an individual mine today. total is the
number of IDs across the requested layers before filtering. returned counts
matches. A layer the service answers with a null ID list and no features is
empty. If every requested layer is empty the result is empty with exit 0. A
filter matching nothing in a populated map exits 2, or 6 when some points could
not be read. When partial, skipped identifies unreadable points by layer and ID.
The fixture retains first and last features and spatial metadata from
each layer. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live check. scripts/provenance.py supplies the output envelopes.
