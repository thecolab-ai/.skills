# Source notes

- Primary owner: Tangerine Telecom
- Primary source: https://www.tangerine.com.au/nbn/nbn-broadband
- Data licence: Tangerine Telecom. No open licence identified.
- Declared outbound hosts: www.tangerine.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One read-only GET. Read names and speeds from the comparison columns,
then join the initial offer cards by normalised name. Check the card count
against the wrapper class. The address-specific options are outside scope.
Keep both typical speeds when the two sections disagree. Do not infer a
discount from general FAQ wording when only a single price appears.
An offer ending or a template change may remove the current markers.
Only attach the new-services banner condition when plan, both prices,
duration and closing date agree. Keep verified comparison speeds when
an individual price card fails. Count only verified cards in
`priced_in_directory`. A broken table or no verifiable cards is an error.
The fixture retains trimmed HTML
structure with invented terms and amounts.
