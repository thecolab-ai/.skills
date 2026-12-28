# Source notes

- Primary owner: ANZ, CommBank, NAB and Westpac
- Primary source: https://api.anz/cds-au/v1/discovery/status
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: api.anz, api.commbank.com.au, openbank.api.nab.com.au, digital-api.westpac.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Public CDR discovery GET with x-v 1 on each bank's public base URI
followed by /cds-au/v1/discovery/status or /cds-au/v1/discovery/outages.
Only one unpaged response is expected. Check its self link. No login,
polling, account data or live service probes. The fixture keeps selected
ANZ status and Westpac schedule fields without bank notice text.

The status timestamp is the bank's update time. Allow five minutes of clock skew. The 24-hour warning
is a local caution, independent of bank policies. The schedule provides
event times without an issue timestamp or coverage guarantee. The latest
start field is an event time only. Report malformed notices, including duplicate fields, by position
(starting at 1). Reject nonempty schedules with no readable notices. Exit 2 for invalid input, 4 for
blocks and rate limits, 5 for unavailable and 6 for malformed replies.

The Commonwealth Bank, NAB and Westpac API hosts returned HTTP 403 for robots.txt, so their crawler rules are unknown.
