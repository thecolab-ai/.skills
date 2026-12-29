# Source notes

- Primary owner: OpenAustralia Foundation
- Primary source: https://data.openaustralia.org.au/origxml/
- Data licence: Commonwealth parliamentary material, CC BY-NC-ND 3.0 per OpenAustralia
- Declared outbound hosts: data.openaustralia.org.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The origxml archive publishes representatives_debates and senate_debates
as dated XML files. Read one file and verify chamber, sitting date and
proof flag. latest_data is the sitting date. Printed times follow the
Canberra clock (AEST or AEDT), with no separate offset. Retrieval is UTC.

Within chamber.xscript read every Questions Without Notice debate in
order. Keep structured question and answer paragraphs including linked
interjections. Check the first member link against the talker ID.
Missing, repeated, nested or unreadable party and electorate labels
are returned as null. They do not invalidate a verified transcript.
Whitespace is normalised. Positions are local to the selected file.
Other proceedings and separate speeches are outside coverage. The offline
sample.xml fixture follows the observed structure with fictional dialogue
and names. The negative fixture house-heading.xml retains only session and
debate metadata from the [25 November 2026 House file](https://data.openaustralia.org.au/origxml/representatives_debates/2026-11-25.xml)
(Commonwealth of Australia via OpenAustralia Foundation). The live file
contained 46 readable blocks. Removing the blocks simulates missing content.

If one section is empty or has speaker links outside recognised blocks,
report coverage_issues and keep readable matches in file order. If a filter
finds no match in partial coverage, the command exits 6.
A search with complete coverage and no matches exits 0. A file without
structured question or answer blocks leaves coverage unknown and exits 6.
