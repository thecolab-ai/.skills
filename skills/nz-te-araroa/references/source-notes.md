# Trail App alerts

- Source: https://thetrailapp-members-api.azurewebsites.net/api/alerts?count=100
- Publisher: Te Araroa Trust
- Page: https://www.teararoa.org.nz/trail-alerts/
- Terms: https://www.teararoa.org.nz/privacy-and-copyright/
- Authentication: none
- Last verified: 2026-12-27

The map embeds https://members.teararoa.org.nz/public/alerts and loads one list. For a selected ID it requests the individual notice. Read only IDs in the current index. Check title, dates, status, type, region and distance markers against the list. Ignore coordinates, inline images and link targets. The fixture retains four index entries and a trimmed paragraph from a Te Araroa Trust notice.

The empty array fixture came from the public index with count=0 on 26 December 2026. Normal requests require count=100 in the final URL, even for an empty array.

The index has no cursor or independent total. Skip all copies of a repeated ID and reject a full page. Use index text for searches, with no extra detail requests. Report unreadable entries and edits over ten minutes ahead as skipped. Flag display windows outside today in New Zealand with one day of tolerance for the unstated time zone. Older edits can still be displayed. The source distinguishes status from alert type. On 23 December 2026 an entry with Open in its title had status Notice and type Closed track. The same alert’s message gave different distances from the index. By 27 December its type had changed to Notice. Do not turn either into an access verdict.

Robots.txt on www.teararoa.org.nz asks for three seconds between requests there. The CLI queries the separate app host.

A verified empty listing exits 0. No alerts listed. Track access remains unknown.
