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

The passenger ETA omits its year. Use the most recent matching calendar date
on or before departure, including across New Year. Check both weekdays and
the departure order. Times such as 14.30 mean 14:30. For a repeated vessel and
passenger ETA, count identical calls once and omit the whole group if
details conflict. List every skipped row number in the warning. Reject an entirely past schedule.

Exit 2 means invalid input or no match in a published schedule. An empty
schedule exits 0 only when its “No Data Found” box is visible. The page always
contains that box, hidden while calls are listed. Exit 4 means blocked or rate
limited, 5 a network error, and 6 unavailable or unexpected page content.
The CLI ignores embedded popups and never requests ship images or exports.
