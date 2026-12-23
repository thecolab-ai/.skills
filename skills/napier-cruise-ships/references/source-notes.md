# Source notes

- Primary owner: Napier Port
- Primary source: https://www.napierport.co.nz/quick-links/cruise-schedule/
- Data licence: © Napier Port. Informational, non-commercial use only. Prominent acknowledgement required.
- Declared outbound hosts: www.napierport.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public page. No paging observed. No local cache. The HTML has a
numbered outer grid containing a nested visit detail grid with a separate
arrival time. Read only the outer cells, verify the header and row sequence,
and compare the call count with visit links. The sample uses the trimmed
nested markup with illustrative values.

Use the year printed in the departure date only when ETA and ETD have
matching weekday, day and month. Check weekday and departure order.
Times such as 14.30 mean 14:30. Fail on ambiguous dates rather than
assuming a year for overnight visits. Reject an entirely past schedule.

Exit 2 means invalid input or no match. Exit 4 means blocked or rate
limited, 5 a network error, and 6 unavailable or unexpected page content.
The CLI ignores embedded popups and never requests ship images or exports.
