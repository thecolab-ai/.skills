# Source notes

- Primary owner: Access Canberra, ACT Government
- Primary source: https://www.data.act.gov.au/Transport/Traffic-speed-camera-locations/426s-vdu4
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use /api/views/426s-vdu4 for rowsUpdatedAt (Unix seconds) and column
counts. Fetch /resource/426s-vdu4.json with a 5000-row ceiling. The
register is small. A full page, missing column, malformed entry or
count mismatch fails with exit 6. The sample trims both replies with
counts adjusted to match. Report an update at least 30 days old explicitly.

The register contains blank objects and duplicates. Count blank objects
separately. Preserve duplicates. Descriptions can be missing. Do not repair
coordinates. Suppress points outside the loose Canberra bounds 148.7–149.41
east and 35–36 south, including an impossible latitude seen in December
2026. Bounds are a sanity check only. Coordinates within them can be wrong.

Exit 2 covers no match or invalid arguments, 4 blocked or rate limited
requests and 5 network failures.
