# Source notes

- Primary owner: Access Canberra
- Primary source: https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/driver-licence-fees
- Data licence: CC BY 4.0, © Australian Capital Territory
- Declared outbound hosts: www.accesscanberra.act.gov.au, creativecommons.org (credit link only)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET for the seven tables under Fees. No paging observed.
Reject next-page links even when the link has multiple relations.
Ignore HTML comments and reject tables inside hidden containers.
The date marked “Fees are correct as at” supplies latest_data, separate
from article modification. Use Canberra local dates (Australia/Sydney,
including daylight saving) for the future and 366-day freshness checks.
The publisher can change fees without notice. Update frequency is unknown.

Keep fee strings as published. Nil is explicit. Missing or extra tables,
unknown headers, broken row boundaries, pagination and future dates
fail closed. Skip isolated unreadable entries with their group, position
and available label. Mark the schedule partial. Fail if no requested entry can be verified and a requested row was unreadable. Exit 2 means invalid input, 4 blocked or rate limited, 5 a
network failure and 6 changed or unusable data. JSON errors include provenance.

The trimmed table fixture is from the credited schedule retrieved
23 December 2026. Table attributes are removed. Live access can be intermittent.

Access Canberra robots.txt asks for at least 20 seconds between requests.

Report any empty tables in `meta.empty_tables` with partial results.
Charges there remain unknown. A request with no readable fees exits 6.
