# Source notes

- Primary owner: Auckland Transport
- Primary source: https://at.govt.nz/bus-train-ferry/event-transport
- Data licence: © Auckland Transport. Personal, non-commercial use only.
- Declared outbound hosts: at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET retrieves all cards in the Events tab. The browser shows
them in batches. Check each ID and heading against the embedded search
index and use field icons to avoid shifting the fare when a venue is absent.
A card omitted by both the search index and markup cannot be detected.
ID and count discrepancies invalidate the index. Skip individual unreadable
cards and ambiguous repeated event links. Match venue guides in the Venues
tab only by unique, normalised full venue name. A missing guide stays null.

The index has a last updated date and no stated publication interval.
Reject future page dates. Warn when the page is over 90 days old or all listed dates have passed. AT can show old listings alongside upcoming events.
The card time is reproduced verbatim. See SKILL.md for terms.
The fixture uses trimmed card markup and synthetic entries.

A verified empty listing exits 0. No events listed. Transport arrangements unknown.
