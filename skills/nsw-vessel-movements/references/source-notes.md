# Source notes

- Primary owner: Port Authority of New South Wales
- Primary source: https://www.portauthoritynsw.com.au/port-operations/newcastle-harbour/newcastle-harbour-daily-vessel-movements
- Data licence: Port Authority of NSW copyright. Restrictions on copying, storage, publication and commercial use.
- Declared outbound hosts: www.portauthoritynsw.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for the selected daily vessel movement board. Other boards use the same structure at [Kembla](https://www.portauthoritynsw.com.au/port-operations/port-kembla/port-kembla-daily-vessel-movements), [Botany](https://www.portauthoritynsw.com.au/port-operations/port-botany/port-botany-daily-vessel-movements), [Yamba](https://www.portauthoritynsw.com.au/port-operations/port-yamba/port-yamba-daily-vessel-movements) and [Eden](https://www.portauthoritynsw.com.au/port-operations/port-eden/port-eden-daily-vessel-movements). No login or cache. These boards had a single table each. Sydney Harbour uses pagination and is excluded.

Check the port's canonical URL, one complete nine-column table and absence of paging. Omit agent details. A board can be short and may contain duplicates. Count entries as displayed. No update cadence or issue time appears, so updated_at is null. The printed board_time is the source date. Warn on entries over six local hours old. Reject dates before yesterday or beyond the next 15 calendar days, including inconsistent weekdays. This conservative window covers the observed fortnight while allowing delayed departures. It cannot prove freshness within that window.

[Terms](https://www.portauthoritynsw.com.au/terms-use) and [copyright](https://www.portauthoritynsw.com.au/legal/copyright-and-disclaimer) restrict reuse including commercialisation and storage. Check permission for the intended use. The fixture models the public table with fictional voyages. The Port Authority’s robots.txt excludes /search. This lookup reads the movement board directly.
