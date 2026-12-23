# VTNZ branches

- Authentication: none
- Last verified: 2026-12-23

The [branch finder](https://branches.vtnz.co.nz/) uses the public
[branches collection](https://web-admin.vtnz.co.nz/api/branches).
The CLI requests the same map point, region, address label, services
and rich text alerts shown on the map or detail page. It reads no account,
booking, partner or repairer data. The site gives no update schedule.

On verification the directory reported 72 branches, of which two had
no listed services. A branch alert can report closure. Preserve alert
text including nested list and link labels, omitting link targets.
Require one page matching the reported total and distinct branch URLs.
Reject split responses and unexpected field types. No source permission
for redistribution established, so fixtures reproduce the public field
structure with invented content.
