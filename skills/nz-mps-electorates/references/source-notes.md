# Source notes

- Owner: Electoral Commission
- Source: https://www.electionresults.govt.nz/electionresults_2026/successful-candidates.html
- Access: server-rendered, read-only HTML; `/robots.txt` answers 404
- Authentication: none
- Last verified: 2026-12-22, from a New Zealand connection
- Reuse terms: unconfirmed; the page carries an Electoral Commission copyright line and no licence

This replaces Parliament's member directory on `www3.parliament.nz`, which is behind a bot wall from
every network tried. The page has one table: a party heading, then one row per member with the name
and either "NAME Electorate" or "List Seat". On 22 December 2026 it held 130 members, 71 of them for
electorates, and said its numbers were updated on 8 December after two recounts.

The page records the election result. It does not change when a member resigns or is replaced, so
records are labelled "as elected".

The site refused this repository's build host with HTTP 403. A refusal or challenge is reported as
`blocked`. Ordinary pages also contain a `challenge-platform` script, so a page counts as a challenge
only when the member table is missing.

No open source was found for member email addresses, or for committee membership: the select-committee
feed's member lists are empty.
