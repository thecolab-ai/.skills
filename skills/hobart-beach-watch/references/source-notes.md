# Source notes

- Primary owner: Derwent Estuary Program
- Primary source: https://www.derwentestuary.org.au/beach-watch/
- Declared outbound hosts: www.derwentestuary.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one in-season page, matching every swimming site against its map popup for the sample date and matching labels. Check the printed site count and forecast date against the current Hobart day. No caching. The source does not guarantee forecast accuracy. This lookup omits general advisories, weather and numerical readings.

Exit 2 indicates invalid arguments or no matching site, 3 missing time zone data, 4 blocked or rate limited, 5 network failure and 6 unavailable or inconsistent forecasts. Inspect `error.message` and any `retry_after`.

[DEP terms](https://www.derwentestuary.org.au/disclaimer/) limit reproduction to non-commercial purposes unless separately authorised. Fixture values are synthetic in trimmed table and popup markup.
