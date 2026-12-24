# Source notes

- Primary owner: Kupu o te Rā
- Primary source: https://kupu.maori.nz/feed.xml
- Data licence: Copyright kupu.maori.nz. No open licence identified.
- Declared outbound hosts: kupu.maori.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The site advertises daily RSS with a rolling window (eleven entries
observed). Convert each item pubDate from GMT to Pacific/Auckland. The
first paragraph of its HTML description repeats the title before the
English gloss. Match both before returning the gloss and lesson URL.
Check day order and continuity. The build timestamp can be much newer
than the newest entry. No independent total is published.

The fixture keeps two dated entries without examples. Exit 2 indicates
bad input or an absent historical date, 4 access refused, 5 network
failure and 6 invalid data or missing today's entry when requested.
