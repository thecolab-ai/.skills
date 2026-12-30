# Source notes

- Primary owner: Theatre North
- Primary source: https://theatrenorth.com.au/whats-on
- Declared outbound hosts: theatrenorth.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the What’s On event cards in a single request. Check each full
data-dates sequence against the visible first and last labels. Never expand
a date range into presumed performances. Skip malformed cards and duplicate
IDs. Reject an entirely past listing.
The theatre updates the site regularly without a fixed publication schedule.

Fetch at most one same-host show link from the programme. Match canonical
URL and page title, then read the pricing summary, additional pricing blocks and paragraphs
mentioning fees. Retain early bird terms between blank lines in show notes. Do not query the ticketing widget. The event metadata can
disagree with advertised running time. Quote the visible Running Time
and Notes panels where present. Session times are outside scope.
See the [disclaimer](https://theatrenorth.com.au/disclaimer) and
[ticket terms](https://theatrenorth.com.au/terms-conditions).
Trimmed fixture uses synthetic titles, prices and dates.

An index without verified cards or a filter miss on a partial programme
exits 6. A filter miss on a complete programme exits 2.
