# Source notes

- Primary owner: Cricsheet
- Primary source: https://cricsheet.org/downloads/
- Data licence: Open Data Commons Attribution License 1.0
- Declared outbound hosts: cricsheet.org
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Each query reads one [BBL](https://cricsheet.org/downloads/bbl_json.zip)
or [WBBL](https://cricsheet.org/downloads/wbb_json.zip) ZIP. Cricsheet
uses WBB in its women's file index. Verify competition, archive count,
match IDs, dates and teams against README.txt before filtering. The
publisher's file creation date is not a match date or an update schedule.
Cricsheet coverage can vary, particularly in earlier seasons.

The season must span consecutive years and include the match year.
An unreadable indexed match is skipped by ID. An inconsistent index,
an archive without verified matches or a filter miss amid damaged
records exits 6. Player of the match comes from the optional JSON
`info.player_of_match` list.

The fixture trims four Cricsheet BBL records and their index entries,
omitting player data and deliveries. Match data is licensed for use under
the Open Data Commons Attribution License. The full licence is in the
original archive's LICENSE.txt and linked in SKILL.md.
