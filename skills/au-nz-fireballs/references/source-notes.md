# Source notes

- Primary owner: NASA/JPL Center for Near Earth Object Studies
- Primary source: https://ssd-api.jpl.nasa.gov/fireball.api
- Data licence: US Government sensor data provided to CNEOS for public release. JPL fair use conditions apply. https://ssd-api.jpl.nasa.gov/doc/
- Declared outbound hosts: ssd-api.jpl.nasa.gov
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use one GET of the default catalogue. Check the version and positional
columns against the [Fireball API](https://ssd-api.jpl.nasa.gov/doc/fireball.html).
Reject a missing or inconsistent count. Warn on a newest global peak over
365 days old. No fixed publication schedule assumed. Treat a null group
of four location fields as unlocated. Flag malformed rows by zero-based
source index and peak when known. GMT peak times are displayed as UTC.
The fixture selects six reports from the public response with count adjusted.

Cache the response and retrieval time in thecolab/fireballs.json under
XDG_CACHE_HOME (default ~/.cache). Expired snapshots are never fallback
data. Exit 2 indicates a filter error, 4 blocking or rate limiting, 5 a
network failure and 6 an unverifiable catalogue.

A search with no located matches exits 6 if a skipped record could be in the requested year.

On 26 December 2026 the [1800-01-01 to 1800-01-02 query](https://ssd-api.jpl.nasa.gov/fireball.api?date-min=1800-01-01&date-max=1800-01-02) returned only the versioned signature and string count `"0"`. The empty fixture preserves that response. The CLI continues to fetch the full catalogue.
