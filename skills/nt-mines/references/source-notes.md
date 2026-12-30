# Source notes

- Primary owner: Northern Territory Geological Survey
- Primary source: https://geoscience.nt.gov.au/contents/prod/Downloads/Mineral_Deposits/MINESITES_kml.zip
- Data licence: Creative Commons Attribution
- Declared outbound hosts: geoscience.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The public catalogue links to a ZIP of KML files on the geoscience server. Read MINESITES.kml and its local schema. The layer has continual maintenance according to the custodian. Use the date of the archived point file as latest_data. Flag exports older than 90 days and reject future dates against the NT calendar (ACST). This is a local freshness limit.

Match SimpleData fields by name. Use Point coordinates directly and omit height. No transformation of the CSV grid coordinates. Preserve collocated IDs. MIN_FIELD, OCCUR_SIZE and MODEL supply optional mineral field, occurrence size and deposit model labels. Keep the published COM_MAJOR label even when the query expands REE. Mark isolated broken entries and ambiguous IDs partial. No upstream pagination.
