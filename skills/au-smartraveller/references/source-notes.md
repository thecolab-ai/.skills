# Source notes

- Primary owner: Australian Department of Foreign Affairs and Trade
- Primary source: https://www.smartraveller.gov.au/destinations-export
- Data licence: Creative Commons Attribution with exclusions, DFAT digital material restrictions
- Declared outbound hosts: www.smartraveller.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

DFAT lists the free destinations export under
[Resources](https://www.smartraveller.gov.au/our-role/resources).
It returns a single JSON list. Fetch the destinations directory separately.
Match entries by URL, destination, region and overall advice level. Where
the notes indicate higher levels, require higher regional advice in the
details. Preserve the wording including repetitions in the export. Decode
entities, normalise spaces and render the feed's encoded apostrophe marker
as a quotation mark.

Updates are event-driven. Use the directory Updated date for each record.
latest_data is the newest of those dates among matches. Check dates against
the Australian east coast calendar (Australia/Sydney including daylight
saving). Never convert the timezone-unspecified API change field. A
disagreement, missing entry or ambiguous link is reported as partial.
Feed totals include the generic no-advice page. Skips identify issues
from either source, so counts need not add to the feed length.

The fixture uses the public field layout with synthetic destinations
and messages. Follow attribution and use conditions in SKILL.md.
