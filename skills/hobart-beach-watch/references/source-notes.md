# Source notes

- Primary owner: Derwent Estuary Program
- Primary source: https://www.derwentestuary.org.au/beach-watch/
- Declared outbound hosts: www.derwentestuary.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one in-season page, matching every swimming site against its map popup for the sample date and matching labels. Check the printed site count and forecast date against the current Hobart day. Keep earlier forecasts from this December–March season with a dated warning. Missing sample dates and labels missing or unrecognised in both sources remain null with a warning. Skip individual sites with inconsistent table and map data. Fail if no verified sites remain, a search misses in partial data, the table count disagrees with the printed total or there are excess map entries. No caching. The source does not guarantee forecast accuracy. This lookup omits general advisories, weather and numerical readings.

Exit 2 indicates invalid arguments or no matching site, 3 missing time zone data, 4 blocked or rate limited, 5 network failure and 6 unavailable or inconsistent forecasts. Inspect `error.message` and any `retry_after`.

[DEP terms](https://www.derwentestuary.org.au/disclaimer/) limit reproduction to non-commercial purposes unless separately authorised. Fixture values are synthetic in trimmed table and popup markup.

A missing or empty site table exits 6 because no empty publication was verified. A filter miss in a complete listing exits 2.
