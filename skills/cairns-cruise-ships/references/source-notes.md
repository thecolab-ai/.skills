# Source notes

- Primary owner: Ports North
- Primary source: https://portsnorth-web.s3.ap-southeast-2.amazonaws.com/CruiseSchedule.pdf
- Data licence: Unknown. Copyright Ports North.
- Declared outbound hosts: portsnorth-web.s3.ap-southeast-2.amazonaws.com
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

This reads the named CruiseSchedule.pdf report from Ports North's public
file host once per request. No cache. The operator describes regular
updates without a fixed interval. At verification the report was about
three months old. Warn at over 30 days and always limit coverage to the
dated document. Page footers must agree.

Crystal Reports places text out of reading order. Accept only the observed
PDF version, compressed streams and ASCII font mappings. Resolve positions
within text blocks and group cells by baseline in the numbered columns
through departure time. Match port, agent, length and capacity cells
separately to a unique numbered row. Withhold these extra fields if their
headings, alignment or values cannot be verified. Keep the timetable and
flag the affected calls.
A damaged numbered call can be skipped if the sequence remains verifiable.
Missing or repeated call numbers still invalidate the schedule. Verify page counts, year, month and call sequence.
Keep printed times even when inconsistent. The fixture retains layout,
headings and footer data with a synthetic call and compressed test wrapper.
No external PDF reader is needed.

A standalone year without calls leaves that year unverified. Report verified
matches in other years with a partial warning. An empty continuation page,
wholly blank schedule or inconclusive search exits 6.
Exit 2 means invalid input or no match in a populated schedule, 4 blocked or rate limited, 5 fetch
failure, 6 changed layout, incomplete document or invalid timestamps.
