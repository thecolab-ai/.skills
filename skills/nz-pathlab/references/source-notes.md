# Source notes

- Primary owner: Pathlab
- Primary source: https://www.pathlab.co.nz/locations/
- Data licence: Pathlab location information. No open licence identified.
- Declared outbound hosts: www.pathlab.co.nz, stockist.co
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read Pathlab's public heading and holiday notice on each request. The
stockist-store-locator element names the public map. The embedded widget
uses GET https://stockist.co/api/v1/{map}/locations/overview.js and
the sibling all endpoint. No credentials, coordinates or user queries
are sent. The overview lists map entries under i. Require no additional
m entries and reconcile the count against the unpaged JSON array.
There is no source timestamp or published update cadence.

Keep the Open Hours custom field and the description as printed, including
newlines. Their dates can be ambiguous. A relative notice marks matching
results partial even when no records are skipped. Missing or unreadable
hours, duplicate IDs and invalid addresses are reported as skipped.
The fixture trims the public markup and three facility examples, with
substituted identifiers and no customer or patient information.

Exit 2 indicates invalid input or no match. Exit 4 signals blocked or
rate-limited access, 5 another network failure and 6 unreliable data or
no verified match in a partial export. No open licence identified.
