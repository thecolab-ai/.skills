# Source notes

- Primary owner: Port Otago Limited
- Primary source: https://www.portotago.co.nz/marine-and-shipping/shipping-schedule/cruise-ships
- Data licence: Copyright Port Otago Limited, all rights reserved
- Declared outbound hosts: www.portotago.co.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the timestamped Cruise ships CSV link on the public schedule only.
The port describes hourly updates in the page metadata. The changing
filename suffix looks like Unix seconds. Warn on apparent export ages over
three hours or all-past dates. Reject timestamps over five minutes ahead.
This cannot date individual entries or confirm when the port updated them.

Compare every CSV row with the server-rendered schedule before filtering.
The webpage may show only a subset at once in a browser. One download
contains arrivals, shifts and departures including calls across midnight.
Reject truncated or mismatched files even if caused by a refresh during
retrieval. A later request may resolve the mismatch. Blank berth and route fields
are unknown. Fixtures retain the observed headers and use synthetic data.
