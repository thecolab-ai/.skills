# Source notes

- Primary owner: Cruising Yacht Club of Australia
- Primary source: https://feeds.cycaracing.com/v2/races/185
- Data licence: CYCA. No open licence found.
- Declared outbound hosts: feeds.cycaracing.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [2024](https://rolexsydneyhobart.com/race/2024/results) and [2025](https://rolexsydneyhobart.com/race/2025/results) pages configure race IDs 178 and 185. Verify the race, category, final clock and embargo using /v2/races/{raceId} and its /at/final/summary. The summary contains divisional leaders only. Fetch /categories/{categoryId}/results/at/final for all results in one request. The CLI checks known category and finisher counts, distinct entry IDs, year paths, placings and time order before filtering. Any later revision to counts requires rechecking the archive.

For final displays the page calls formatElapsedTime on correctedTime for both tables. Show the difference from the Sydney race start in DD:HH:MM:SS, labelled elapsed for Line Honours and corrected for IRC. The separate elapsedTime field contains year-one placeholders. Both editions ran entirely in AEDT. The fixture retains two IRC finishers and a retirement from 2025. It omits owners, crews and positions on the water. CYCA publishes no update schedule or licence on the feed. Check reuse rights with the organiser.
