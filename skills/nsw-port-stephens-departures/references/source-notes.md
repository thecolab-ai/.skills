# Love Port Stephens

- Primary source: https://loveps.com.au/departures/
- Authentication: none
- Last verified: 2026-12-27
- Data licence: no open licence found. The [FAQ](https://loveps.com.au/faq/) points to individual operators' booking terms.
- Access mode: html-readonly

One public board GET and, for ferry matches, a second GET for the [ferry FAQ](https://loveps.com.au/tea-gardens-ferry/). No cookies, booking requests or cache. The site's robots policy allows this page. The fixture retains the structure with invented names and times. Use the embedded departures ItemList for today and tomorrow. The separate JSON feed only covers today and can be empty late at night. Exclude booking offers and generic location fields.

Require contiguous positions, published total and agreement with the displayed operator, service and time columns. When the total agrees, mark events with duplicate displayed times for the same operator and service as unverified. A duplicate structured event without a duplicate displayed time remains an error, as do changed headers, inconsistent totals or more than one minute of forward clock skew. Skip individual unverified events including unknown states and inconsistent offsets. Fail if no verified match remains on a partial board. Read the vessel after the middle dot and duration from the matching visible row. Warn on a different Sydney day or a board over 15 minutes old. Resolve relative columns against the board date. A fresh board can still contain stale operator data.

On 23 December at 23:56 AEDT the visible table and structured data agreed on 15 departures for 24 December, including three each way for Tea Gardens Ferry and three Dolphin Discovery services.

At Sydney midnight the table briefly lacked an update time. Warn when the time is absent and require agreement with the dated events. After refresh, all 15 moved to today and the next column added six 25 December ferry times. The undated FAQ excludes Christmas Day. Require its operating days answer for any ferry matches and warn of possible conflicts. Do not remove published times or resolve the disagreement.

On 27 December 2026 AEDT the board returned the notice in `unavailable.html`, then 38 departures. A displayed time for 28 December ended in “(sold out)” and matched a scheduled event. Compare the time without that suffix. Seat availability remains outside the lookup. No empty two-day board was verified.

The robots.txt exclusion for /api/storage/ does not cover the board or FAQ.
